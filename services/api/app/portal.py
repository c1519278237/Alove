"""Desktop/web companion UI, using the existing durable database and auth."""

import asyncio
import hashlib
import hmac
import json
import secrets
import sqlite3
from contextlib import closing
from datetime import timedelta
from pathlib import Path

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import String, Text, func, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from .config import get_settings
from .database import Base, engine, get_db
from .deps import get_current_user
from .models import Conversation, Family, FamilyMember, Message, User
from .security import decrypt_text, encrypt_text, new_id, utc_now

router = APIRouter(prefix="/api/v1/portal", tags=["desktop-web"])


class PortalRecord(Base):
    __tablename__ = "portal_records"
    key: Mapped[str] = mapped_column(String(160), primary_key=True)
    value: Mapped[str] = mapped_column(Text)


def read(db, key, default=None):
    row = db.get(PortalRecord, key)
    return json.loads(decrypt_text(row.value)) if row else default


def write(db, key, value):
    row = db.get(PortalRecord, key)
    if row is None:
        row = PortalRecord(key=key, value="")
        db.add(row)
    row.value = encrypt_text(json.dumps(value, ensure_ascii=False))
    db.commit()


def admin(request: Request, db: Session = Depends(get_db)):
    try:
        token = request.headers.get("Authorization", "").removeprefix("Bearer ")
        data = jwt.decode(token, get_settings().app_secret_key, algorithms=["HS256"])
        account = read(db, "administrator")
        if (
            data.get("type") != "portal_admin"
            or not account
            or data.get("sub") != account["username"]
        ):
            raise ValueError()
        return data["sub"]
    except Exception:
        raise HTTPException(401, "请先登录管理员账号") from None


class AdminLogin(BaseModel):
    username: str = Field(min_length=3, max_length=60)
    password: str = Field(min_length=10, max_length=128)


@router.get("/status")
def status(db: Session = Depends(get_db)):
    return {
        "admin_initialized": read(db, "administrator") is not None,
        "storage": "SQLite 持久化存储",
        "version": "2.0",
    }


@router.post("/admin/setup")
def setup(payload: AdminLogin, request: Request, db: Session = Depends(get_db)):
    if request.client.host not in {"127.0.0.1", "::1", "testclient"}:
        raise HTTPException(403, "仅允许在本机初始化管理员")
    if read(db, "administrator"):
        raise HTTPException(409, "管理员已经创建，请登录")
    salt = secrets.token_hex(24)
    digest = hashlib.pbkdf2_hmac("sha256", payload.password.encode(), salt.encode(), 600000).hex()
    write(db, "administrator", {"username": payload.username, "salt": salt, "digest": digest})
    return {"ok": True}


_attempts = {}


@router.post("/admin/login")
def login(payload: AdminLogin, request: Request, db: Session = Depends(get_db)):
    key = request.client.host
    attempts = [t for t in _attempts.get(key, []) if (utc_now() - t).total_seconds() < 300]
    if len(attempts) >= 8:
        raise HTTPException(429, "尝试过多，请五分钟后重试")
    _attempts[key] = attempts + [utc_now()]
    account = read(db, "administrator")
    if not account:
        raise HTTPException(401, "请先创建管理员")
    digest = hashlib.pbkdf2_hmac(
        "sha256", payload.password.encode(), account["salt"].encode(), 600000
    ).hex()
    if payload.username != account["username"] or not hmac.compare_digest(
        digest, account["digest"]
    ):
        raise HTTPException(401, "账号或密码不正确")
    _attempts.pop(key, None)
    token = jwt.encode(
        {"sub": account["username"], "type": "portal_admin", "exp": utc_now() + timedelta(hours=8)},
        get_settings().app_secret_key,
        algorithm="HS256",
    )
    return {"access_token": token}


@router.get("/admin/overview", dependencies=[Depends(admin)])
def overview(db: Session = Depends(get_db)):
    users = db.scalars(select(User).order_by(User.created_at.desc())).all()
    return {
        "users": [
            {
                "id": u.id,
                "name": u.display_name,
                "status": u.status,
                "created_at": u.created_at.isoformat(),
            }
            for u in users
        ],
        "families": db.scalar(select(func.count()).select_from(Family)),
        "conversations": db.scalar(select(func.count()).select_from(Conversation)),
        "messages": db.scalar(select(func.count()).select_from(Message)),
        "storage": str(engine.url.database),
    }


class UserState(BaseModel):
    status: str = Field(pattern="^(active|disabled)$")


@router.patch("/admin/users/{user_id}", dependencies=[Depends(admin)])
def user_state(user_id: str, body: UserState, db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if not user or user.deleted_at:
        raise HTTPException(404, "用户不存在")
    user.status = body.status
    db.commit()
    return {"ok": True}


class AssistantIn(BaseModel):
    id: str | None = None
    name: str = Field(min_length=1, max_length=60)
    base_url: str = Field(max_length=400)
    model: str = Field(min_length=1, max_length=150)
    api_key: str = Field(default="", max_length=500)
    active: bool = False


def public_assistant(item):
    return {k: v for k, v in item.items() if k != "api_key"} | {
        "key_configured": bool(item.get("api_key"))
    }


@router.get("/assistants")
def assistants(db: Session = Depends(get_db)):
    return [public_assistant(x) for x in read(db, "assistants", [])]


@router.post("/admin/assistants", dependencies=[Depends(admin)])
def save_assistant(body: AssistantIn, db: Session = Depends(get_db)):
    from urllib.parse import urlparse

    parsed = urlparse(body.base_url)
    if (
        parsed.scheme not in {"https", "http"}
        or not parsed.hostname
        or parsed.username
        or parsed.password
    ):
        raise HTTPException(422, "请输入完整的 API 地址，例如 https://api.deepseek.com/v1")
    items = read(db, "assistants", [])
    item = body.model_dump()
    item["id"] = body.id or new_id()
    old = next((x for x in items if x["id"] == item["id"]), None)
    if not item["api_key"] and old:
        item["api_key"] = old.get("api_key", "")
    items = [x for x in items if x["id"] != item["id"]]
    if item["active"]:
        for x in items:
            x["active"] = False
    items.append(item)
    write(db, "assistants", items)
    return public_assistant(item)


@router.delete("/admin/assistants/{assistant_id}", dependencies=[Depends(admin)])
def remove_assistant(assistant_id: str, db: Session = Depends(get_db)):
    write(db, "assistants", [x for x in read(db, "assistants", []) if x["id"] != assistant_id])
    return {"ok": True}


@router.post("/admin/assistants/{assistant_id}/test", dependencies=[Depends(admin)])
async def test_assistant(assistant_id: str, db: Session = Depends(get_db)):
    from .ai.providers import OpenAICompatibleProvider

    if get_settings().ai_provider == "local_transformers":
        raise HTTPException(409, "本机文字模式已停用远程助手测试")
    item = next((x for x in read(db, "assistants", []) if x["id"] == assistant_id), None)
    if not item:
        raise HTTPException(404, "助手不存在")
    if not item.get("api_key"):
        raise HTTPException(422, "请先填写 API 密钥")
    settings = get_settings().model_copy(
        update={
            "ai_base_url": item["base_url"],
            "ai_api_key": item["api_key"],
            "ai_model": item["model"],
            "ai_max_tokens": 30,
            "ai_timeout_seconds": 15,
        }
    )
    try:
        result = await OpenAICompatibleProvider(settings).chat(
            [{"role": "user", "content": "请回复连接成功"}]
        )
        return {"ok": True, "text": result.text, "latency_ms": result.latency_ms}
    except Exception:
        raise HTTPException(502, "连接失败，请检查接口地址、模型名称、密钥及服务余额") from None


@router.get("/profile")
def profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return read(
        db, "profile:" + user.id, {"bio": "", "avatar": "", "city": "", "elder_mode": False}
    ) | {"name": user.display_name}


class ProfileIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    bio: str = Field(default="", max_length=300)
    city: str = Field(default="", max_length=60)
    avatar: str = Field(default="", max_length=400000)
    elder_mode: bool = False


@router.put("/profile")
def save_profile(
    body: ProfileIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    if body.avatar and not body.avatar.startswith(
        ("data:image/png;base64,", "data:image/jpeg;base64,", "data:image/webp;base64,")
    ):
        raise HTTPException(422, "头像仅支持 PNG、JPEG 和 WebP")
    user.display_name = body.name
    write(db, "profile:" + user.id, body.model_dump())
    return body.model_dump()


class ChatIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = None


@router.get("/chats")
def chats(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Conversation)
        .where(Conversation.owner_user_id == user.id, Conversation.status.in_(["active", "ended"]))
        .order_by(Conversation.started_at.desc())
        .limit(20)
    ).all()
    return [
        {
            "id": c.id,
            "date": c.started_at.isoformat(),
            "status": c.status,
            "messages": [
                {
                    "id": m.id,
                    "role": m.role,
                    "text": decrypt_text(m.text_encrypted),
                    "evidence_count": len(m.evidence_refs or []),
                    "provider": (
                        (m.source or "").partition(":")[0] if m.role == "assistant" else None
                    ),
                    "model": (m.source or "").partition(":")[2] if m.role == "assistant" else None,
                }
                for m in db.scalars(
                    select(Message)
                    .where(Message.conversation_id == c.id)
                    .order_by(Message.created_at)
                ).all()
            ],
        }
        for c in rows
    ]


@router.post("/chat")
async def chat(body: ChatIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from .routers.conversations import execute_chat_turn, require_owned_conversation

    if body.conversation_id:
        conversation = require_owned_conversation(db, body.conversation_id, user.id)
    else:
        family = db.scalar(
            select(Family)
            .join(FamilyMember, Family.id == FamilyMember.family_id)
            .where(
                FamilyMember.user_id == user.id,
                FamilyMember.status == "active",
                Family.status == "active",
            )
        )
        if not family:
            family = Family(name=user.display_name + "的家庭", created_by=user.id)
            db.add(family)
            db.flush()
            db.add(FamilyMember(family_id=family.id, user_id=user.id, role="admin"))
            db.flush()
        conversation = Conversation(family_id=family.id, owner_user_id=user.id)
        db.add(conversation)
        db.commit()
    try:
        _, answer, result = await execute_chat_turn(db, conversation=conversation, text=body.text)
        db.commit()
        return {
            "conversation_id": conversation.id,
            "id": answer.id,
            "evidence_count": len(answer.evidence_refs or []),
            "text": decrypt_text(answer.text_encrypted),
            "provider": result.provider,
            "model": result.model,
        }
    except HTTPException:
        raise
    except Exception as exc:
        from .errors import AppError

        if isinstance(exc, AppError):
            raise
        db.rollback()
        raise HTTPException(502, "AI 服务暂时不可用，请检查管理员配置的接口") from None


class SpeechIn(BaseModel):
    text: str = Field(min_length=1, max_length=1500)
    voice: str = "zh-CN-XiaoxiaoNeural"


@router.get("/capabilities")
def capabilities():
    return {"local_text_only": get_settings().ai_provider == "local_transformers"}


@router.post("/speech")
async def speech(body: SpeechIn, user: User = Depends(get_current_user)):
    if get_settings().ai_provider == "local_transformers":
        raise HTTPException(409, "本机文字模式已停用联网朗读")
    import edge_tts

    if body.voice not in {"zh-CN-XiaoxiaoNeural", "zh-CN-YunxiNeural", "zh-CN-XiaoyiNeural"}:
        raise HTTPException(422, "不支持的声线")
    try:

        async def generate():
            audio = bytearray()
            async for chunk in edge_tts.Communicate(body.text, body.voice, rate="-5%").stream():
                if chunk["type"] == "audio":
                    audio.extend(chunk["data"])
            if not audio:
                raise ValueError("empty")
            return bytes(audio)

        data = await asyncio.wait_for(generate(), timeout=25)
        return Response(data, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})
    except Exception:
        raise HTTPException(503, "自然语音服务连接失败，可使用设备朗读或稍后重试") from None


@router.get("/admin/backup", dependencies=[Depends(admin)])
def backup():
    if engine.url.get_backend_name() != "sqlite":
        raise HTTPException(409, "当前数据库请使用服务器备份工具")
    import tempfile

    with tempfile.TemporaryDirectory() as temp:
        target = Path(temp) / "guiyin-backup.db"
        with (
            closing(sqlite3.connect(engine.url.database)) as source,
            closing(sqlite3.connect(target)) as dest,
        ):
            source.backup(dest)
        data = target.read_bytes()
    return Response(
        data,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": 'attachment; filename="guiyin-backup.db"',
            "Cache-Control": "no-store",
        },
    )
