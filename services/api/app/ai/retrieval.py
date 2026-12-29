import hmac
import json
import re
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..deps import require_membership
from ..models import Consent, KnowledgeChunk, KnowledgeDocument, Memory
from ..security import decrypt_text, utc_now
from .embeddings import build_embedding_service, cosine_similarity, local_hash_embedding


@dataclass(slots=True)
class Evidence:
    source_type: str
    source_id: str
    title: str
    excerpt: str
    score: float


def _tokens(text: str) -> set[str]:
    latin = set(re.findall(r"[a-zA-Z0-9_]{2,}", text.lower()))
    chinese = "".join(re.findall(r"[\u4e00-\u9fff]", text))
    bigrams = {chinese[i : i + 2] for i in range(max(0, len(chinese) - 1))}
    return latin | bigrams


def _score(query: str, candidate: str) -> float:
    query_tokens = _tokens(query)
    if not query_tokens:
        return 0.0
    matched = query_tokens & _tokens(candidate)
    return len(matched) / len(query_tokens)


def _can_use_family_document(
    db: Session,
    *,
    family_id: str,
    user_id: str,
    document_owner_id: str,
    is_elder: bool,
) -> bool:
    if document_owner_id == user_id or not is_elder:
        return True
    grants = db.scalars(
        select(Consent).where(
            Consent.family_id == family_id,
            Consent.subject_user_id == user_id,
            Consent.consent_type == "family_knowledge",
            Consent.revoked_at.is_(None),
        )
    ).all()
    for grant in grants:
        if grant.grantee_user_id not in {None, document_owner_id}:
            continue
        if grant.expires_at is None:
            return True
        expires_at = grant.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=utc_now().tzinfo)
        if expires_at > utc_now():
            return True
    return False


def _visible_memories(family_id: str, user_id: str):
    now = utc_now()
    return select(Memory).where(
        Memory.family_id == family_id,
        Memory.owner_user_id == user_id,
        Memory.confirmation_status == "confirmed",
        Memory.deleted_at.is_(None),
        Memory.valid_from.is_(None) | (Memory.valid_from <= now),
        Memory.valid_until.is_(None) | (Memory.valid_until > now),
    )


def _document_visible(
    db: Session, document: KnowledgeDocument, family_id: str, user_id: str, role: str
) -> bool:
    if document.family_id != family_id or document.status != "active":
        return False
    allowed = (
        document.visibility_scope == "family"
        or document.owner_user_id == user_id
        or (document.visibility_scope == "elder_only" and role == "elder")
        or (document.visibility_scope == "child_only" and role in {"child", "admin"})
    )
    return allowed and _can_use_family_document(
        db,
        family_id=family_id,
        user_id=user_id,
        document_owner_id=document.owner_user_id,
        is_elder=role == "elder",
    )


def evidence_ref(row: Evidence) -> dict[str, str]:
    # Only bind the displayed fields. Never persist another copy of the excerpt.
    payload = json.dumps([row.source_type, row.source_id, row.title, row.excerpt]).encode()
    return {
        "source_type": row.source_type,
        "source_id": row.source_id,
        "tag": hmac.digest(get_settings().app_secret_key.encode(), payload, "sha256").hex(),
    }


def read_evidence(
    db: Session, family_id: str, user_id: str, refs: list[dict[str, str]]
) -> list[Evidence]:
    """Recheck access without rerunning retrieval or substituting newer text."""
    member = require_membership(db, family_id, user_id)
    visible = []
    for ref in refs:
        kind, key = ref["source_type"], ref["source_id"]
        if kind == "memory":
            memory = db.scalar(_visible_memories(family_id, user_id).where(Memory.id == key))
            if not memory:
                continue
            title = "已确认记忆"
            excerpt = (decrypt_text(memory.content_encrypted) or "")[:240]
        elif kind in {"knowledge", "knowledge_chunk"}:
            if kind == "knowledge_chunk":
                chunk = db.get(KnowledgeChunk, key)
                if not chunk or chunk.family_id != family_id or chunk.status != "active":
                    continue
                doc = db.get(KnowledgeDocument, chunk.document_id)
                encrypted = chunk.content_encrypted
            else:
                doc = db.get(KnowledgeDocument, key)
                encrypted = doc.content_encrypted if doc else None
            if not doc or not _document_visible(db, doc, family_id, user_id, member.role):
                continue
            title = doc.title
            excerpt = (decrypt_text(encrypted) or "")[:320]
        else:
            continue
        row = Evidence(kind, key, title, excerpt, 0.0)
        if hmac.compare_digest(evidence_ref(row)["tag"], ref["tag"]):
            visible.append(row)
    return visible


def retrieve_family_context(
    db: Session,
    *,
    family_id: str,
    user_id: str,
    query: str,
    limit: int = 4,
) -> list[Evidence]:
    member = require_membership(db, family_id, user_id)
    candidates: list[Evidence] = []
    settings = get_settings()
    try:
        query_vector = build_embedding_service(settings).embed([query]).vectors[0]
    except Exception:
        query_vector = local_hash_embedding(query, settings.embedding_dimensions)
    documents = db.scalars(
        select(KnowledgeDocument).where(
            KnowledgeDocument.family_id == family_id,
            KnowledgeDocument.status == "active",
        )
    ).all()
    visible_documents: dict[str, KnowledgeDocument] = {}
    for document in documents:
        if not _document_visible(db, document, family_id, user_id, member.role):
            continue
        visible_documents[document.id] = document

    if visible_documents:
        chunks = db.scalars(
            select(KnowledgeChunk).where(
                KnowledgeChunk.family_id == family_id,
                KnowledgeChunk.document_id.in_(visible_documents),
                KnowledgeChunk.status == "active",
            )
        ).all()
        chunked_document_ids = {chunk.document_id for chunk in chunks}
        for chunk in chunks:
            document = visible_documents[chunk.document_id]
            content = decrypt_text(chunk.content_encrypted) or ""
            lexical_score = _score(query, document.title + " " + content)
            vector: list[float] = []
            if chunk.embedding_json:
                try:
                    vector = [float(value) for value in json.loads(chunk.embedding_json)]
                except (TypeError, ValueError, json.JSONDecodeError):
                    vector = []
            if not vector or len(vector) != len(query_vector):
                vector = local_hash_embedding(
                    document.title + "\n" + content, len(query_vector)
                )
            vector_score = max(0.0, cosine_similarity(query_vector, vector))
            score = round(0.65 * vector_score + 0.35 * lexical_score, 6)
            if score > 0:
                candidates.append(
                    Evidence("knowledge_chunk", chunk.id, document.title, content[:320], score)
                )
        for document_id, document in visible_documents.items():
            if document_id in chunked_document_ids:
                continue
            content = decrypt_text(document.content_encrypted) or ""
            lexical_score = _score(query, document.title + " " + content)
            vector_score = max(
                0.0,
                cosine_similarity(
                    query_vector,
                    local_hash_embedding(document.title + "\n" + content, len(query_vector)),
                ),
            )
            score = round(0.65 * vector_score + 0.35 * lexical_score, 6)
            if score > 0:
                candidates.append(
                    Evidence("knowledge", document.id, document.title, content[:320], score)
                )

    memories = db.scalars(_visible_memories(family_id, user_id)).all()
    for memory in memories:
        content = decrypt_text(memory.content_encrypted) or ""
        lexical_score = _score(query, content)
        vector_score = max(
            0.0,
            cosine_similarity(query_vector, local_hash_embedding(content, len(query_vector))),
        )
        score = round(0.65 * vector_score + 0.35 * lexical_score, 6)
        if score > 0:
            candidates.append(Evidence("memory", memory.id, "已确认记忆", content[:240], score))

    candidates.sort(key=lambda item: item.score, reverse=True)
    return candidates[:limit]
