"""Find the passages of a knowledge base that answer a question.

Two searches run on the base's ready chunks: by meaning (the question's
embedding against the chunks') and by words (BM25). Each gives twice the
passages wanted; their rankings are merged by reciprocal rank, so a passage
both find comes first and one only a single search finds can still make it.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
import logging

from .processing import current_query_embedding
from .store import BaseRecord, ChunkHit, KnowledgeStore

logger = logging.getLogger(__name__)

TOP_K = 5
# Each search gives this many times the passages wanted.
CANDIDATE_FACTOR = 2
# Reciprocal rank fusion: a passage scores 1 / (RANK_OFFSET + rank) in each list.
RANK_OFFSET = 60

EmbedQuery = Callable[[str], Awaitable[list[float]]]


@dataclass
class SearchResult:
    hits: list[ChunkHit] = field(default_factory=list)
    # Why nothing could be searched: "not_ready" (no embedding model, or the
    # base was made with another one) or "failed" (the embedding service).
    problem: str = ""


async def search_base(
    store: KnowledgeStore,
    base: BaseRecord,
    query: str,
    *,
    top_k: int = TOP_K,
    embedding: tuple[str, EmbedQuery] | None = None,
) -> SearchResult:
    """The passages of *base* that best answer *query*, best first.

    *embedding* is the group's model as (key, embed one query); by default the
    one set now.
    """
    embedding = embedding or current_query_embedding()
    if embedding is None:
        return SearchResult(problem="not_ready")
    model, embed = embedding
    if base.embedding_model and base.embedding_model != model:
        return SearchResult(problem="not_ready")
    if not base.embedding_model:
        # Nothing processed yet with any model: nothing to find.
        return SearchResult()
    wanted = max(1, top_k) * CANDIDATE_FACTOR
    try:
        vector = await embed(query)
    except Exception as exc:
        logger.warning("Embedding a search failed: %s", str(exc) or type(exc).__name__)
        return SearchResult(problem="failed")
    by_meaning = await store.search_by_meaning(base.id, vector, wanted)
    by_words = await store.search_by_words(base.id, query, wanted)
    return SearchResult(fuse([by_meaning, by_words])[: max(1, top_k)])


def fuse(rankings: list[list[ChunkHit]]) -> list[ChunkHit]:
    """One ranking from several, by reciprocal rank; ties keep the first list's order."""
    scores: dict[str, float] = {}
    hits: dict[str, ChunkHit] = {}
    for ranking in rankings:
        for rank, hit in enumerate(ranking, 1):
            scores[hit.chunk_id] = scores.get(hit.chunk_id, 0.0) + 1.0 / (RANK_OFFSET + rank)
            hits.setdefault(hit.chunk_id, hit)
    order = sorted(scores, key=lambda chunk_id: -scores[chunk_id])
    return [
        ChunkHit(**{**hits[chunk_id].__dict__, "score": scores[chunk_id]})
        for chunk_id in order
    ]


__all__ = ["SearchResult", "fuse", "search_base"]
