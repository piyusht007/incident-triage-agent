"""Pluggable dense embedders.

* ``HashingEmbedder`` - offline, deterministic, zero-download. Signed feature hashing
  of word unigrams, word bigrams and character trigrams, with sublinear scaling and
  L2 normalisation. It is a stand-in for a neural model so the whole pipeline, tests
  and CI run without network access or API keys.
* ``OpenAIEmbedder`` - OpenAI or Azure OpenAI embeddings (``pip install .[openai]``).
"""

from __future__ import annotations

import hashlib
import itertools
import os
from typing import Protocol

import numpy as np

from triage.text import tokenize


class Embedder(Protocol):
    name: str

    def embed(self, texts: list[str]) -> np.ndarray:
        """Return an (n, dim) float32 matrix of L2-normalised vectors."""
        ...


def _l2_normalise(matrix: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return (matrix / norms).astype(np.float32)


class HashingEmbedder:
    def __init__(self, dim: int = 2048) -> None:
        self.dim = dim
        self.name = f"hashing-{dim}"

    def _features(self, text: str) -> list[tuple[str, float]]:
        tokens = tokenize(text)
        feats: list[tuple[str, float]] = [(f"w:{t}", 1.0) for t in tokens]
        feats += [(f"b:{a}_{b}", 0.5) for a, b in itertools.pairwise(tokens)]
        for t in tokens:
            padded = f"<{t}>"
            feats += [(f"c:{padded[i : i + 3]}", 0.25) for i in range(len(padded) - 2)]
        return feats

    def _bucket(self, feature: str) -> tuple[int, float]:
        digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
        value = int.from_bytes(digest, "little")
        return value % self.dim, 1.0 if (value >> 63) & 1 else -1.0

    def embed(self, texts: list[str]) -> np.ndarray:
        out = np.zeros((len(texts), self.dim), dtype=np.float32)
        for row, text in enumerate(texts):
            for feature, weight in self._features(text):
                idx, sign = self._bucket(feature)
                out[row, idx] += sign * weight
        out = np.sign(out) * np.log1p(np.abs(out))
        return _l2_normalise(out)


class OpenAIEmbedder:
    """OpenAI / Azure OpenAI embeddings. Azure is used when AZURE_OPENAI_ENDPOINT is set."""

    def __init__(self, model: str | None = None, batch_size: int = 64) -> None:
        try:
            import openai
        except ImportError as exc:  # pragma: no cover - optional dependency
            raise RuntimeError("Install the optional extra: pip install -e '.[openai]'") from exc

        if os.getenv("AZURE_OPENAI_ENDPOINT"):
            self.client = openai.AzureOpenAI(
                azure_endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
                api_key=os.getenv("AZURE_OPENAI_API_KEY"),
                api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-10-21"),
            )
            self.model = model or os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT", "text-embedding-3-small")
        else:
            self.client = openai.OpenAI()
            self.model = model or os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")
        self.batch_size = batch_size
        self.name = f"openai-{self.model}"

    def embed(self, texts: list[str]) -> np.ndarray:  # pragma: no cover - network
        vectors: list[list[float]] = []
        for start in range(0, len(texts), self.batch_size):
            batch = texts[start : start + self.batch_size]
            response = self.client.embeddings.create(model=self.model, input=batch)
            vectors.extend(item.embedding for item in response.data)
        return _l2_normalise(np.asarray(vectors, dtype=np.float32))


def get_embedder(name: str) -> Embedder:
    name = name.lower()
    if name.startswith("hashing"):
        dim = int(name.split("-", 1)[1]) if "-" in name else 2048
        return HashingEmbedder(dim=dim)
    if name in {"openai", "azure", "azure-openai"}:
        return OpenAIEmbedder()
    raise ValueError(f"Unknown embedder '{name}'. Use 'hashing' or 'openai'.")
