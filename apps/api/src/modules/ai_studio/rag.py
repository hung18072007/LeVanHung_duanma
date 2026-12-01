import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from modules.ai_studio.models import AIKnowledgeDoc

WORD_RE = re.compile(r"[\w\u00C0-\u024F\u1E00-\u1EFF]+", re.UNICODE)


async def retrieve_knowledge_chunks(
    session: AsyncSession, query: str, limit: int = 2
) -> list[tuple[str, str]]:
    """Truy xuất tài liệu hướng dẫn VYRO phù hợp nhất (RAG)."""
    rows = (await session.execute(select(AIKnowledgeDoc))).scalars().all()
    if not rows:
        return []
    q_words = {w.lower() for w in WORD_RE.findall(query) if len(w) >= 2}
    scored: list[tuple[int, AIKnowledgeDoc]] = []
    for doc in rows:
        doc_words = {w.lower() for w in WORD_RE.findall(f"{doc.title} {doc.chunk_text}")}
        overlap = len(q_words & doc_words)
        scored.append((overlap, doc))
    scored.sort(key=lambda item: item[0], reverse=True)
    top = [doc for score, doc in scored[:limit] if score > 0]
    if not top:
        top = [rows[0]]
    return [(d.title, d.chunk_text) for d in top]
