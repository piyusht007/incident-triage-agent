import numpy as np
import pytest

from triage.chunking import Chunk
from triage.embeddings import HashingEmbedder, get_embedder
from triage.index import build_index, load_retriever
from triage.retrieval import HybridRetriever, LexicalOverlapReranker, reciprocal_rank_fusion


def test_rrf_rewards_agreement_between_retrievers():
    fused = reciprocal_rank_fusion({"bm25": [1, 2, 3], "dense": [3, 1, 4]}, k=60)
    order = [doc for doc, _, _ in fused]
    assert order[0] == 1  # ranked 1st and 2nd
    assert order[1] == 3  # ranked 3rd and 1st
    assert fused[0][2] == {"bm25": 1, "dense": 2}
    assert fused[0][1] == pytest.approx(1 / 61 + 1 / 62)


def test_rrf_weights():
    fused = reciprocal_rank_fusion({"a": [1], "b": [2]}, weights={"b": 2.0})
    assert fused[0][0] == 2


def test_hashing_embedder_is_deterministic_and_normalised():
    emb = HashingEmbedder(dim=512)
    a = emb.embed(["certificate expired on the gateway"])
    b = emb.embed(["certificate expired on the gateway"])
    assert np.allclose(a, b)
    assert np.linalg.norm(a[0]) == pytest.approx(1.0, rel=1e-5)


def test_hashing_embedder_similarity_ordering():
    emb = HashingEmbedder()
    q, close, far = emb.embed(["tls certificate expiring", "the TLS certificates expired", "kafka consumer lag"])
    assert q @ close > q @ far


def test_get_embedder():
    assert get_embedder("hashing-256").dim == 256
    with pytest.raises(ValueError):
        get_embedder("nope")


@pytest.mark.parametrize("mode", ["bm25", "dense", "hybrid"])
def test_retriever_modes_find_the_right_runbook(settings, mode):
    retriever = load_retriever(settings, mode=mode)
    hits = retriever.search("x509 certificate has expired for api.lumora.example", k=3)
    assert hits[0].chunk.runbook_id == "tls-cert-expiry"
    assert len(hits) == 3


def test_hybrid_results_record_both_ranks(settings):
    hits = load_retriever(settings, mode="hybrid").search("Patroni has no leader, database in recovery mode", k=5)
    assert hits[0].chunk.runbook_id == "postgres-failover"
    assert set(hits[0].ranks) == {"bm25", "dense"}


def test_service_filter_and_reranker(settings):
    retriever = load_retriever(settings, reranker=LexicalOverlapReranker())
    hits = retriever.search("high latency mitigation", k=5, service="payments-api")
    assert all(h.chunk.service in {"payments-api", "all"} for h in hits)


def test_index_manifest_and_rebuild(settings):
    manifest = build_index(settings)
    assert manifest["num_runbooks"] == 27
    assert (settings.index_dir / "embeddings.npy").exists()
    assert load_retriever(settings).matrix.shape == (manifest["num_chunks"], manifest["dim"])


def test_invalid_mode_rejected():
    chunk = Chunk("a#b", "a", "A", "B", "b", "some text here")
    with pytest.raises(ValueError):
        HybridRetriever([chunk], HashingEmbedder(), mode="magic")
