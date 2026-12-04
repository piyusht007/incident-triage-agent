from triage.chunking import CITATION_RE, chunk_markdown, load_runbooks, parse_front_matter
from triage.config import PROJECT_ROOT

DOC = """---
id: demo-runbook
title: Demo runbook
service: payments-api
severity: SEV2
tags: latency, demo
---
# Demo runbook

Intro paragraph.

## Symptoms
- p99 is high.

## Mitigation Steps
1. Scale out.
2. Roll back.
"""


def test_front_matter_parsed():
    meta, body = parse_front_matter(DOC)
    assert meta["id"] == "demo-runbook"
    assert meta["tags"] == "latency, demo"
    assert body.startswith("# Demo runbook")


def test_heading_aware_chunks_carry_metadata():
    chunks = chunk_markdown(DOC, "fallback")
    assert [c.section for c in chunks] == ["Overview", "Symptoms", "Mitigation Steps"]
    mitigation = chunks[-1]
    assert mitigation.chunk_id == "demo-runbook#mitigation-steps"
    assert mitigation.citation == "[demo-runbook#mitigation-steps]"
    assert mitigation.service == "payments-api"
    assert mitigation.tags == ["latency", "demo"]
    assert "Roll back" in mitigation.text
    assert "Demo runbook" in mitigation.index_text()


def test_long_sections_split_on_list_items_and_share_citation():
    long_doc = "## Diagnosis\n" + "\n".join(f"- step {i} " + "word " * 40 for i in range(10))
    chunks = chunk_markdown(long_doc, "long", max_chars=500)
    assert len(chunks) > 1
    assert all(len(c.text) <= 500 for c in chunks)
    assert {c.citation for c in chunks} == {"[long#diagnosis]"}
    assert chunks[1].chunk_id == "long#diagnosis-p1"


def test_corpus_loads_with_standard_sections():
    chunks = load_runbooks(PROJECT_ROOT / "data" / "runbooks")
    runbooks = {c.runbook_id for c in chunks}
    assert 20 <= len(runbooks) <= 30
    for rb in runbooks:
        slugs = {c.section_slug for c in chunks if c.runbook_id == rb}
        assert {"symptoms", "diagnosis", "mitigation", "escalation"} <= slugs, rb


def test_citation_regex():
    text = "Scale out [payments-api-latency#mitigation] and see [tls-cert-expiry#diagnosis]."
    assert CITATION_RE.findall(text) == [
        ("payments-api-latency", "mitigation"),
        ("tls-cert-expiry", "diagnosis"),
    ]
