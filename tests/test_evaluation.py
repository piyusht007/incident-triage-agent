import json

import pytest

from triage.chunking import load_runbooks
from triage.config import PROJECT_ROOT
from triage.evaluation import (
    GOLDEN_PATH,
    format_report,
    key_fact_coverage,
    load_golden,
    recall_at_k,
    reciprocal_rank,
    run_eval,
)


@pytest.fixture(scope="module")
def corpus_text():
    chunks = load_runbooks(PROJECT_ROOT / "data" / "runbooks")
    text = {}
    for c in chunks:
        text[c.runbook_id] = text.get(c.runbook_id, "") + "\n" + c.text
    return text


def test_golden_set_has_exactly_50_valid_items(corpus_text):
    lines = [line for line in GOLDEN_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(lines) == 50
    items = load_golden()
    assert len({i.id for i in items}) == 50
    for item in items:
        assert item.question and item.key_facts
        assert set(item.expected_runbooks) <= set(corpus_text), item.id


def test_key_facts_are_present_in_expected_runbooks(corpus_text):
    """Guards against typos in the golden set: every fact must be answerable from the corpus."""
    for item in load_golden():
        source = "\n".join(corpus_text[rb] for rb in item.expected_runbooks)
        for fact in item.key_facts:
            assert key_fact_coverage(source, [fact]) == 1.0, (item.id, fact)


def test_metric_helpers():
    assert recall_at_k(["a", "b", "c"], ["c", "d"], 3) == 0.5
    assert recall_at_k(["a", "b", "c"], ["c"], 2) == 0.0
    assert reciprocal_rank(["a", "b", "c"], ["b"]) == 0.5
    assert reciprocal_rank(["a"], ["z"]) == 0.0
    assert key_fact_coverage("Run `UNLINK` now", ["unlink", "bigkeys"]) == 0.5


def test_eval_gate_passes_offline(settings, tmp_path):
    report = run_eval(settings, ablation=False)
    assert report.passed, report.failures
    assert report.metrics["citation_grounded"] == 1.0
    assert "RESULT: PASS" in format_report(report)


def test_eval_gate_fails_under_threshold(settings, tmp_path):
    golden = tmp_path / "g.jsonl"
    golden.write_text(
        json.dumps(
            {
                "id": "x",
                "question": "Redis OOM maxmemory",
                "expected_runbooks": ["redis-memory-pressure"],
                "key_facts": ["a fact that is not in any runbook"],
            }
        )
        + "\n",
        encoding="utf-8",
    )
    report = run_eval(settings, golden_path=golden, ablation=False)
    assert not report.passed
    assert any("key_fact_coverage" in f for f in report.failures)
