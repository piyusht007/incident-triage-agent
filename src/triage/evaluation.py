"""Offline evaluation: retrieval recall@k / MRR, citation correctness and key-fact coverage.

Golden set format (``evals/golden.jsonl``, one JSON object per line)::

    {"id": "q01", "question": "...", "expected_runbooks": ["payments-api-latency"],
     "key_facts": ["800 ms", "--replicas=12"]}
"""

from __future__ import annotations

import asyncio
import json
import re
import statistics
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from triage.agent import TriageAgent
from triage.config import PROJECT_ROOT, Settings
from triage.index import load_retriever
from triage.llm import LLMProvider, MockProvider
from triage.logs_db import LogStore
from triage.retrieval import MODES
from triage.tool_client import LocalToolClient, MCPToolClient, ToolClient
from triage.tools import Toolbox

GOLDEN_PATH = PROJECT_ROOT / "evals" / "golden.jsonl"
DEFAULT_THRESHOLDS = {
    "recall@5": 0.95,
    "mrr": 0.90,
    "citation_correctness": 0.85,
    "citation_grounded": 1.00,
    "key_fact_coverage": 0.80,
}
JUDGE_PROMPT = """You grade incident-triage answers. Given the QUESTION, the RUNBOOK EXCERPTS the
assistant retrieved and the ANSWER, rate faithfulness (every claim supported by the excerpts) and
usefulness for an on-call engineer from 1 (bad) to 5 (excellent).
Reply with JSON only: {"score": <1-5>, "reason": "<one sentence>"}"""


@dataclass
class GoldenItem:
    id: str
    question: str
    expected_runbooks: list[str]
    key_facts: list[str]


@dataclass
class EvalReport:
    metrics: dict[str, float]
    per_question: list[dict[str, Any]]
    ablation: dict[str, dict[str, float]] = field(default_factory=dict)
    failures: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.failures


def load_golden(path: Path = GOLDEN_PATH) -> list[GoldenItem]:
    items = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.strip():
            items.append(GoldenItem(**json.loads(line)))
    return items


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower().replace("`", "")).strip()


def dedup_runbooks(results: list[dict[str, Any]]) -> list[str]:
    return list(dict.fromkeys(r["runbook_id"] for r in results))


def recall_at_k(ranked: list[str], expected: list[str], k: int) -> float:
    return len(set(ranked[:k]) & set(expected)) / len(expected)


def reciprocal_rank(ranked: list[str], expected: list[str]) -> float:
    for i, rb in enumerate(ranked, start=1):
        if rb in expected:
            return 1.0 / i
    return 0.0


def key_fact_coverage(answer: str, facts: list[str]) -> float:
    answer_n = _norm(answer)
    return sum(_norm(f) in answer_n for f in facts) / len(facts) if facts else 1.0


def retrieval_metrics(toolbox_retriever, items: list[GoldenItem], depth: int = 20) -> dict[str, float]:
    r1, r3, r5, rr = [], [], [], []
    for item in items:
        ranked = dedup_runbooks([s.to_dict() for s in toolbox_retriever.search(item.question, k=depth)])
        r1.append(recall_at_k(ranked, item.expected_runbooks, 1))
        r3.append(recall_at_k(ranked, item.expected_runbooks, 3))
        r5.append(recall_at_k(ranked, item.expected_runbooks, 5))
        rr.append(reciprocal_rank(ranked, item.expected_runbooks))
    return {
        "recall@1": statistics.mean(r1),
        "recall@3": statistics.mean(r3),
        "recall@5": statistics.mean(r5),
        "mrr": statistics.mean(rr),
    }


def llm_judge(provider: LLMProvider, question: str, answer: str, retrieved: list[dict]) -> float | None:
    """Optional LLM-as-judge hook. Returns a 1-5 score, or None if the reply is unparseable."""
    excerpts = "\n\n".join(f"{r['cite']}\n{r['text']}" for r in retrieved[:5])
    messages = [
        {"role": "system", "content": JUDGE_PROMPT},
        {"role": "user", "content": f"QUESTION:\n{question}\n\nRUNBOOK EXCERPTS:\n{excerpts}\n\nANSWER:\n{answer}"},
    ]
    reply = provider.complete(messages, None).content or ""
    match = re.search(r"\{.*\}", reply, re.S)
    try:
        return float(json.loads(match.group(0))["score"]) if match else None
    except (ValueError, KeyError, json.JSONDecodeError):
        return None


async def _run_agent_over(items: list[GoldenItem], provider: LLMProvider, client: ToolClient) -> list:
    agent = TriageAgent(provider, client)
    return [await agent.run(item.question) for item in items]


def run_eval(
    settings: Settings | None = None,
    *,
    golden_path: Path = GOLDEN_PATH,
    provider: LLMProvider | None = None,
    judge: LLMProvider | None = None,
    use_mcp: bool = False,
    thresholds: dict[str, float] | None = None,
    ablation: bool = True,
    limit: int | None = None,
) -> EvalReport:
    settings = settings or Settings.from_env()
    items = load_golden(golden_path)[:limit]
    provider = provider or MockProvider()
    toolbox = Toolbox(load_retriever(settings), LogStore(settings.db_path), settings.top_k)

    metrics = retrieval_metrics(toolbox.retriever, items)

    async def agent_pass():
        if use_mcp:
            async with MCPToolClient() as client:
                return await _run_agent_over(items, provider, client)
        return await _run_agent_over(items, provider, LocalToolClient(toolbox))

    results = asyncio.run(agent_pass())

    per_question = []
    cite_correct, grounded, coverage, judge_scores = [], [], [], []
    for item, res in zip(items, results, strict=True):
        cites = res.citations
        correct = sum(c["runbook_id"] in item.expected_runbooks for c in cites) / len(cites) if cites else 0.0
        cov = key_fact_coverage(res.answer, item.key_facts)
        cite_correct.append(correct)
        grounded.append(res.grounded_ratio)
        coverage.append(cov)
        row = {
            "id": item.id,
            "top_runbook": res.retrieved[0]["runbook_id"] if res.retrieved else None,
            "citation_correctness": round(correct, 3),
            "key_fact_coverage": round(cov, 3),
            "tools": [t["tool"] for t in res.tool_trace],
        }
        if judge is not None:
            score = llm_judge(judge, item.question, res.answer, res.retrieved)
            row["judge"] = score
            if score is not None:
                judge_scores.append(score)
        per_question.append(row)

    metrics.update(
        {
            "citation_correctness": statistics.mean(cite_correct),
            "citation_grounded": statistics.mean(grounded),
            "key_fact_coverage": statistics.mean(coverage),
        }
    )
    if judge_scores:
        metrics["llm_judge_score"] = statistics.mean(judge_scores)

    abl: dict[str, dict[str, float]] = {}
    if ablation:
        for mode in MODES:
            abl[mode] = retrieval_metrics(load_retriever(settings, mode=mode), items)

    thresholds = {**DEFAULT_THRESHOLDS, **(thresholds or {})}
    failures = [
        f"{name} = {metrics[name]:.3f} < threshold {minimum:.2f}"
        for name, minimum in thresholds.items()
        if name in metrics and metrics[name] < minimum
    ]
    return EvalReport(metrics, per_question, abl, failures)


def format_report(report: EvalReport, thresholds: dict[str, float] | None = None, n: int | None = None) -> str:
    thresholds = {**DEFAULT_THRESHOLDS, **(thresholds or {})}
    lines = [
        f"Evaluation over {n or len(report.per_question)} golden questions",
        "",
        "| Metric | Value | Threshold | Status |",
        "|---|---:|---:|:---:|",
    ]
    for name, value in report.metrics.items():
        limit = thresholds.get(name)
        status = "-" if limit is None else ("PASS" if value >= limit else "FAIL")
        lines.append(f"| {name} | {value:.3f} | {'-' if limit is None else f'{limit:.2f}'} | {status} |")
    if report.ablation:
        lines += [
            "",
            "Retrieval ablation (same golden set)",
            "",
            "| Retriever | Recall@1 | Recall@3 | Recall@5 | MRR |",
            "|---|---:|---:|---:|---:|",
        ]
        for mode, m in report.ablation.items():
            lines.append(
                f"| {mode} | {m['recall@1']:.3f} | {m['recall@3']:.3f} | {m['recall@5']:.3f} | {m['mrr']:.3f} |"
            )
    weakest = sorted(report.per_question, key=lambda r: (r["key_fact_coverage"], r["citation_correctness"]))[:5]
    lines += ["", "Weakest questions:"]
    lines += [
        f"  {r['id']}: coverage={r['key_fact_coverage']:.2f} citations={r['citation_correctness']:.2f} "
        f"top={r['top_runbook']}"
        for r in weakest
    ]
    lines += ["", "RESULT: PASS" if report.passed else "RESULT: FAIL\n  " + "\n  ".join(report.failures)]
    return "\n".join(lines)
