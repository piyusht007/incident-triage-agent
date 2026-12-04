"""Build, persist and load the runbook index (chunks + dense vectors).

BM25 is rebuilt in memory at load time (milliseconds for this corpus); dense vectors
are cached on disk because real embedding models cost money and time. The manifest
stores a corpus fingerprint so a stale index is rebuilt automatically.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

from triage.chunking import Chunk, load_runbooks
from triage.config import Settings
from triage.embeddings import get_embedder
from triage.retrieval import HybridRetriever, Reranker


def corpus_fingerprint(runbook_dir: Path) -> str:
    h = hashlib.sha256()
    for path in sorted(Path(runbook_dir).glob("*.md")):
        h.update(path.name.encode())
        h.update(path.read_bytes())
    return h.hexdigest()[:16]


def build_index(settings: Settings) -> dict:
    chunks = load_runbooks(settings.runbook_dir)
    embedder = get_embedder(settings.embedder)
    matrix = embedder.embed([c.index_text() for c in chunks])

    settings.index_dir.mkdir(parents=True, exist_ok=True)
    (settings.index_dir / "chunks.json").write_text(
        json.dumps([c.to_dict() for c in chunks], indent=1), encoding="utf-8"
    )
    np.save(settings.index_dir / "embeddings.npy", matrix)
    manifest = {
        "embedder": embedder.name,
        "dim": int(matrix.shape[1]),
        "num_chunks": len(chunks),
        "num_runbooks": len({c.runbook_id for c in chunks}),
        "corpus_fingerprint": corpus_fingerprint(settings.runbook_dir),
    }
    (settings.index_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def _index_is_fresh(settings: Settings) -> bool:
    manifest_path = settings.index_dir / "manifest.json"
    if not manifest_path.exists():
        return False
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    return (
        manifest.get("corpus_fingerprint") == corpus_fingerprint(settings.runbook_dir)
        and manifest.get("embedder") == get_embedder(settings.embedder).name
    )


def load_retriever(settings: Settings, *, mode: str | None = None, reranker: Reranker | None = None) -> HybridRetriever:
    if not _index_is_fresh(settings):
        build_index(settings)
    chunks = [Chunk.from_dict(d) for d in json.loads((settings.index_dir / "chunks.json").read_text(encoding="utf-8"))]
    matrix = np.load(settings.index_dir / "embeddings.npy")
    return HybridRetriever(
        chunks,
        get_embedder(settings.embedder),
        matrix,
        mode=mode or settings.retrieval_mode,
        reranker=reranker,
    )
