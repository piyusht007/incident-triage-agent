"""Hybrid retrieval: BM25 + dense vectors fused with Reciprocal Rank Fusion (RRF).

    query --> BM25 (top-N) ----\
                                +--> RRF fuse --> [optional reranker] --> top-k chunks
    query --> dense (top-N) ---/

RRF score for a document d is ``sum_r w_r / (k + rank_r(d))`` (Cormack et al., 2009).
It needs no score calibration between lexical and vector retrievers, which is why it
is the default fusion method here.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

import numpy as np
from rank_bm25 import BM25Okapi

from triage.chunking import Chunk
from triage.embeddings import Embedder
from triage.text import tokenize

MODES = ("bm25", "dense", "hybrid")


@dataclass
class ScoredChunk:
    chunk: Chunk
    score: float
    ranks: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict:
        c = self.chunk
        return {
            "cite": c.citation,
            "runbook_id": c.runbook_id,
            "title": c.title,
            "section": c.section,
            "section_slug": c.section_slug,
            "service": c.service,
            "severity": c.severity,
            "score": round(self.score, 5),
            "ranks": self.ranks,
            "text": c.text,
        }


class Reranker(Protocol):
    """Optional second stage, e.g. a cross-encoder or an LLM reranker."""

    def rerank(self, query: str, results: list[ScoredChunk]) -> list[ScoredChunk]: ...


class LexicalOverlapReranker:
    """Tiny example reranker: boosts chunks whose section title overlaps the query."""

    def __init__(self, weight: float = 0.01) -> None:
        self.weight = weight

    def rerank(self, query: str, results: list[ScoredChunk]) -> list[ScoredChunk]:
        q = set(tokenize(query))
        for r in results:
            header = set(tokenize(f"{r.chunk.title} {r.chunk.section}"))
            r.score += self.weight * len(q & header)
        return sorted(results, key=lambda r: r.score, reverse=True)


def reciprocal_rank_fusion(
    rankings: dict[str, list[int]], k: int = 60, weights: dict[str, float] | None = None
) -> list[tuple[int, float, dict[str, int]]]:
    """Fuse ranked lists of document indices. Returns (doc, score, {retriever: rank})."""
    scores: dict[int, float] = {}
    ranks: dict[int, dict[str, int]] = {}
    for name, ranking in rankings.items():
        w = (weights or {}).get(name, 1.0)
        for rank, doc in enumerate(ranking, start=1):
            scores[doc] = scores.get(doc, 0.0) + w / (k + rank)
            ranks.setdefault(doc, {})[name] = rank
    fused = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
    return [(doc, score, ranks[doc]) for doc, score in fused]


class HybridRetriever:
    def __init__(
        self,
        chunks: list[Chunk],
        embedder: Embedder,
        matrix: np.ndarray | None = None,
        *,
        mode: str = "hybrid",
        candidate_k: int = 20,
        rrf_k: int = 60,
        reranker: Reranker | None = None,
    ) -> None:
        if mode not in MODES:
            raise ValueError(f"mode must be one of {MODES}")
        self.chunks = chunks
        self.embedder = embedder
        self.mode = mode
        self.candidate_k = candidate_k
        self.rrf_k = rrf_k
        self.reranker = reranker
        self.bm25 = BM25Okapi([tokenize(c.index_text()) for c in chunks])
        self.matrix = matrix if matrix is not None else embedder.embed([c.index_text() for c in chunks])

    def _bm25_ranking(self, query: str) -> tuple[list[int], np.ndarray]:
        scores = self.bm25.get_scores(tokenize(query))
        order = [int(i) for i in np.argsort(-scores, kind="stable") if scores[i] > 0]
        return order[: self.candidate_k], scores

    def _dense_ranking(self, query: str) -> tuple[list[int], np.ndarray]:
        sims = self.matrix @ self.embedder.embed([query])[0]
        order = [int(i) for i in np.argsort(-sims, kind="stable")]
        return order[: self.candidate_k], sims

    def search(self, query: str, k: int = 5, service: str | None = None) -> list[ScoredChunk]:
        if self.mode == "bm25":
            order, scores = self._bm25_ranking(query)
            results = [ScoredChunk(self.chunks[i], float(scores[i]), {"bm25": r}) for r, i in enumerate(order, 1)]
        elif self.mode == "dense":
            order, sims = self._dense_ranking(query)
            results = [ScoredChunk(self.chunks[i], float(sims[i]), {"dense": r}) for r, i in enumerate(order, 1)]
        else:
            bm25_order, _ = self._bm25_ranking(query)
            dense_order, _ = self._dense_ranking(query)
            fused = reciprocal_rank_fusion({"bm25": bm25_order, "dense": dense_order}, k=self.rrf_k)
            results = [ScoredChunk(self.chunks[i], s, ranks) for i, s, ranks in fused]

        if service:
            results = [r for r in results if r.chunk.service in {service, "all"}] or results
        if self.reranker is not None:
            results = self.reranker.rerank(query, results)
        return results[:k]
