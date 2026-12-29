from datetime import timedelta

from conftest import auth
from test_core_flow import bootstrap_family, create_consent

from app.database import SessionLocal
from app.models import KnowledgeChunk, Memory, Message
from app.security import encrypt_text, utc_now


def test_history_rechecks_access_and_excerpt(client):
    child, cid, elder, eid, family = bootstrap_family(client)
    grant = create_consent(client, elder, eid, cid, family, "family_knowledge")
    headers = auth(elder)
    for i in range(4):
        response = client.post(
            f"/api/v1/families/{family}/knowledge",
            headers=auth(child),
            json={"title": f"晚饭{i}", "content": f"晚饭一起喝汤{i}", "visibility_scope": "family"},
        )
        assert response.status_code == 201
    chat = client.post("/api/v1/conversations", headers=headers, json={"family_id": family}).json()[
        "id"
    ]
    path = f"/api/v1/conversations/{chat}/messages"
    turn = client.post(path, headers=headers, json={"text": "晚饭一起喝汤"}).json()
    answer = turn["assistant_message"]
    assert answer["evidence_count"] == len(turn["evidence"]) == 4
    url = f"{path}/{answer['id']}/evidence"
    response = client.get(url, headers=headers)
    assert response.json() == turn["evidence"]
    assert "no-store" in response.headers["Cache-Control"]
    assert client.get(url, headers=auth(child)).status_code == 404
    assert (
        client.get(f"{path}/{turn['user_message']['id']}/evidence", headers=headers).status_code
        == 404
    )
    assert client.get(path, headers=headers).json()[-1] == answer
    client.post(f"/api/v1/conversations/{chat}/end", headers=headers).raise_for_status()
    assert client.get(url, headers=headers).json() == turn["evidence"]
    history = client.get("/api/v1/portal/chats", headers=headers).json()[0]["messages"][-1]
    assert history["id"] == answer["id"] and history["evidence_count"] == 4
    assert "evidence" not in history
    with SessionLocal() as db:
        refs = db.get(Message, answer["id"]).evidence_refs
        assert set(refs[0]) == {"source_type", "source_id", "tag"}
        db.get(KnowledgeChunk, refs[0]["source_id"]).content_encrypted = encrypt_text("无关内容")
        db.get(KnowledgeChunk, refs[1]["source_id"]).status = "deleted"
        db.commit()
    assert client.get(url, headers=headers).json() == turn["evidence"][2:]
    client.post(f"/api/v1/consents/{grant['id']}/revoke", headers=headers).raise_for_status()
    assert client.get(url, headers=headers).json() == []
    client.delete(f"/api/v1/conversations/{chat}", headers=headers).raise_for_status()
    assert client.get(url, headers=headers).status_code == 404
    with SessionLocal() as db:
        assert db.get(Message, answer["id"]).evidence_refs is None


def test_portal_review_skips_expired_memory(client):
    _, _, elder, eid, family = bootstrap_family(client)
    headers = auth(elder)
    with SessionLocal() as db:
        memory = Memory(
            family_id=family,
            owner_user_id=eid,
            content_encrypted=encrypt_text("喜欢桂花茶"),
            confirmation_status="confirmed",
        )
        db.add(memory)
        db.commit()
        mid = memory.id
    chat = client.post("/api/v1/conversations", headers=headers, json={"family_id": family}).json()[
        "id"
    ]
    payload = {"conversation_id": chat, "text": "喜欢桂花茶"}
    answer = client.post("/api/v1/portal/chat", headers=headers, json=payload).json()
    assert answer["evidence_count"] == 1
    url = f"/api/v1/conversations/{chat}/messages/{answer['id']}/evidence"
    assert client.get(url, headers=headers).json()[0]["excerpt"] == "喜欢桂花茶"
    with SessionLocal() as db:
        db.get(Memory, mid).valid_until = utc_now() - timedelta(days=1)
        db.commit()
    assert client.get(url, headers=headers).json() == []
    again = client.post("/api/v1/portal/chat", headers=headers, json=payload).json()
    assert again["evidence_count"] == 0


def test_legacy_schema_adds_only_nullable_refs():
    from sqlalchemy import text

    from app.database import create_schema, engine

    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE messages DROP COLUMN evidence_refs"))
        conn.execute(
            text(
                "INSERT INTO messages "
                "(id,conversation_id,role,text_encrypted,source,safety_labels,created_at) "
                "VALUES ('old','example','assistant','hidden','app','[]',CURRENT_TIMESTAMP)"
            )
        )
    create_schema()
    create_schema()
    with SessionLocal() as db:
        assert db.get(Message, "old").evidence_refs is None
