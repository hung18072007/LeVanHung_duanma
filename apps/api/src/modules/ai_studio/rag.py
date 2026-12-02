import hashlib
import math
import re
import uuid

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.database import generate_uuid7
from modules.ai_studio.guardrails import neutralize_document_chunk
from modules.ai_studio.models import AIKnowledgeChunk, AIKnowledgeDoc

WORD_RE = re.compile(r"[\w\u00C0-\u024F\u1E00-\u1EFF]+", re.UNICODE)
EMBEDDING_DIM = 64


def clean_document_text(raw: str) -> str:
    lines = [re.sub(r"\s+", " ", line).strip() for line in raw.splitlines()]
    return "\n".join(line for line in lines if line)


def chunk_document_text(text: str, *, chunk_size: int = 600, overlap: int = 80) -> list[str]:
    clean = clean_document_text(text)
    if not clean:
        return []
    if len(clean) <= chunk_size:
        return [clean]
    chunks: list[str] = []
    start = 0
    while start < len(clean):
        end = min(len(clean), start + chunk_size)
        if end < len(clean):
            last_space = clean.rfind(" ", start + chunk_size // 2, end)
            if last_space > start:
                end = last_space
        piece = clean[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= len(clean):
            break
        start = max(start + 1, end - overlap)
    return chunks


def compute_text_embedding(text: str, dim: int = EMBEDDING_DIM) -> list[float]:
    """
    Vector feature hash L2-normalized tương thích cả SQLite dev & pgvector prod
    khi chưa nối API embedding ngoài.
    """
    vec = [0.0] * dim
    tokens = [w.lower() for w in WORD_RE.findall(text) if len(w) >= 2]
    if not tokens:
        return vec
    for tok in tokens:
        digest = hashlib.blake2b(tok.encode("utf-8"), digest_size=4).digest()
        bucket = int.from_bytes(digest, "little") % dim
        vec[bucket] += 1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [round(v / norm, 5) for v in vec]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    return sum(x * y for x, y in zip(a, b, strict=True))


async def ingest_knowledge_document(
    session: AsyncSession,
    *,
    owner_id: uuid.UUID | None,
    title: str,
    content: str,
    visibility: str = "USER_PRIVATE",
    source_type: str = "TEXT",
    media_id: uuid.UUID | None = None,
) -> AIKnowledgeDoc:
    clean = clean_document_text(content)
    doc_id = generate_uuid7()
    slug = f"doc-{doc_id.hex[:12]}"
    doc = AIKnowledgeDoc(
        id=doc_id,
        owner_id=owner_id,
        media_id=media_id,
        doc_slug=slug,
        title=title.strip()[:150],
        visibility=visibility,
        source_type=source_type,
        status="READY",
        chunk_text=clean[:4000],
    )
    session.add(doc)
    await session.flush()

    for idx, chunk in enumerate(chunk_document_text(clean)):
        safe_chunk = neutralize_document_chunk(chunk)
        session.add(
            AIKnowledgeChunk(
                id=generate_uuid7(),
                document_id=doc.id,
                chunk_index=idx,
                content=safe_chunk,
                embedding_json=compute_text_embedding(safe_chunk),
                metadata_json={"title": doc.title, "visibility": visibility},
            )
        )
    await session.commit()
    return doc


async def retrieve_knowledge_chunks(
    session: AsyncSession,
    query: str,
    limit: int = 3,
    *,
    viewer_id: uuid.UUID | None = None,
    is_admin: bool = False,
) -> list[tuple[str, str]]:
    """
    Truy xuất RAG với kiểm tra phân quyền dữ liệu nghiêm ngặt:
    - PUBLIC: mọi người dùng đọc được.
    - ADMIN: chỉ Admin/Mod đọc được.
    - USER_PRIVATE: chỉ owner_id == viewer_id đọc được (không bao giờ rò rỉ sang user khác).
    """
    allowed_clauses = [AIKnowledgeDoc.visibility == "PUBLIC"]
    if is_admin:
        allowed_clauses.append(AIKnowledgeDoc.visibility == "ADMIN")
    if viewer_id is not None:
        allowed_clauses.append(
            (AIKnowledgeDoc.visibility == "USER_PRIVATE") & (AIKnowledgeDoc.owner_id == viewer_id)
        )

    docs = (
        (
            await session.execute(
                select(AIKnowledgeDoc).where(
                    or_(*allowed_clauses), AIKnowledgeDoc.status == "READY"
                )
            )
        )
        .scalars()
        .all()
    )
    if not docs:
        return []

    doc_map = {d.id: d for d in docs}
    chunk_rows = (
        (
            await session.execute(
                select(AIKnowledgeChunk).where(
                    AIKnowledgeChunk.document_id.in_(list(doc_map.keys()))
                )
            )
        )
        .scalars()
        .all()
    )

    q_words = {w.lower() for w in WORD_RE.findall(query) if len(w) >= 2}
    q_vec = compute_text_embedding(query)

    candidates: list[tuple[float, str, str]] = []
    if chunk_rows:
        for ch in chunk_rows:
            doc = doc_map[ch.document_id]
            c_words = {w.lower() for w in WORD_RE.findall(f"{doc.title} {ch.content}")}
            overlap = len(q_words & c_words)
            cos = cosine_similarity(q_vec, list(ch.embedding_json or []))
            score = overlap * 1.5 + cos * 3.0
            if overlap > 0 or cos >= 0.25:
                candidates.append((score, doc.title, ch.content))

    # Fallback cho các tài liệu legacy chỉ lưu chunk_text trực tiếp trên AIKnowledgeDoc
    docs_with_chunks = {ch.document_id for ch in chunk_rows}
    for doc in docs:
        if doc.id in docs_with_chunks:
            continue
        d_words = {w.lower() for w in WORD_RE.findall(f"{doc.title} {doc.chunk_text}")}
        overlap = len(q_words & d_words)
        if overlap > 0:
            candidates.append(
                (float(overlap) * 1.5, doc.title, neutralize_document_chunk(doc.chunk_text))
            )

    candidates.sort(key=lambda item: item[0], reverse=True)
    return [(title, text) for _, title, text in candidates[:limit]]
