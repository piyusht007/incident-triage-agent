"""Provider-pluggable chat LLMs with tool calling (OpenAI message format).

* ``MockProvider`` - deterministic, offline. It follows the same protocol as a real model
  (emit tool calls, read tool results, write a cited answer) using simple heuristics and
  extractive answer composition. Used by tests, CI and the offline eval gate.
* ``OpenAIProvider`` - OpenAI or Azure OpenAI chat completions with function calling.
"""

from __future__ import annotations

import json
import math
import os
import re
from dataclasses import dataclass, field
from typing import Any, Protocol

from triage.logs_db import SERVICES
from triage.text import tokenize


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class LLMResponse:
    content: str | None
    tool_calls: list[ToolCall] = field(default_factory=list)


class LLMProvider(Protocol):
    name: str

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None) -> LLMResponse: ...


# --------------------------------------------------------------------------- mock

SERVICE_ALIASES = {
    "payment api": "payments-api",
    "payments api": "payments-api",
    "charges": "payments-api",
    "checkout page": "checkout-web",
    "checkout frontend": "checkout-web",
    "order queue": "orders-worker",
    "orders queue": "orders-worker",
    "orders.created": "orders-worker",
    "rabbitmq": "orders-worker",
    "database": "postgres",
    "postgresql": "postgres",
    "pgbouncer": "postgres",
    "session cache": "redis",
    "kafka": "ledger-consumer",
    "ledger": "ledger-consumer",
    "webhook": "webhook-dispatcher",
    "invoice": "billing-cron",
    "email": "notification-service",
    "gateway": "api-gateway",
    "login": "auth-service",
    "jwks": "auth-service",
    "elasticsearch": "search-service",
    "inventory": "inventory-service",
}
_INCIDENT_RE = re.compile(r"\bINC-\d{3,6}\b", re.IGNORECASE)
_UNIT_SPLIT_RE = re.compile(r"\n+|(?<=[.!?])\s+(?=[A-Z`])")


def detect_service(text: str) -> str | None:
    lowered = text.lower()
    for service in sorted(SERVICES, key=len, reverse=True):
        if service in lowered or service.replace("-", " ") in lowered:
            return service
    for alias, service in SERVICE_ALIASES.items():
        if alias in lowered:
            return service
    return None


# Per answer block: (section slug, heading in the answer, max items).
ANSWER_PLAN = (("diagnosis", "Diagnose", 2), ("mitigation", "Mitigate", 3), ("escalation", "Escalate", 1))


def _stems(text: str) -> set[str]:
    """Crude prefix stemming so 'mitigate' matches 'Mitigation' and 'retries' matches 'retry'."""
    return {t[:5] for t in tokenize(text)}


def _clean_unit(unit: str) -> str:
    return re.sub(r"^\s*(?:[-*]|\d+\.)\s*", "", unit).strip()


def _best_units(question: str, text: str, n: int) -> list[str]:
    """Pick the n sentences/list items with the highest stem overlap with the question,
    returned in their original runbook order (ties keep runbook order)."""
    q = _stems(question)
    units = [u for u in (_clean_unit(x) for x in _UNIT_SPLIT_RE.split(text)) if len(tokenize(u)) >= 3]
    scored = sorted(range(len(units)), key=lambda i: (-len(q & _stems(units[i])) / math.sqrt(len(units[i])), i))
    return [units[i] for i in sorted(scored[:n])]


class MockProvider:
    """Deterministic stand-in for an LLM. Not smart - predictable, which is the point.

    Step 0: search runbooks with the raw description, fetch any INC-xxxx ids, query logs for a
            service named in the text.
    Step 1: follow-up search scoped to the top runbook ("<title> diagnosis mitigation escalation")
            and query logs for the service of any fetched incident.
    Final:  extractive answer - likely issue, incident + log evidence, then the most question-relevant
            diagnosis / mitigation / escalation items, each with an inline [runbook#section] citation.
    """

    name = "mock"

    def __init__(self, log_window: str = "1h") -> None:
        self.log_window = log_window

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None) -> LLMResponse:
        question = next(m["content"] for m in messages if m["role"] == "user")
        calls_made: dict[str, tuple[str, dict]] = {}
        for m in messages:
            for tc in m.get("tool_calls") or []:
                calls_made[tc["id"]] = (tc["function"]["name"], json.loads(tc["function"]["arguments"]))
        results = [
            (calls_made[m["tool_call_id"]][0], calls_made[m["tool_call_id"]][1], json.loads(m["content"]))
            for m in messages
            if m["role"] == "tool" and m.get("tool_call_id") in calls_made
        ]
        step = sum(1 for m in messages if m["role"] == "assistant" and m.get("tool_calls"))

        if tools and step == 0:
            calls = [ToolCall("call_search", "search_runbooks", {"query": question, "k": 5})]
            for i, inc in enumerate(dict.fromkeys(x.upper() for x in _INCIDENT_RE.findall(question))):
                calls.append(ToolCall(f"call_inc{i}", "get_incident", {"incident_id": inc}))
            service = detect_service(question)
            if service:
                calls.append(
                    ToolCall(
                        "call_logs", "query_logs", {"service": service, "window": self.log_window, "level": "WARN"}
                    )
                )
            return LLMResponse(None, calls)

        if tools and step == 1:
            follow_ups = []
            first = next((p for n, _, p in results if n == "search_runbooks"), {})
            if first.get("results"):
                title = first["results"][0]["title"]
                follow_ups.append(
                    ToolCall(
                        "call_search_followup",
                        "search_runbooks",
                        {"query": f"{title} diagnosis mitigation escalation", "k": 8},
                    )
                )
            queried = {args.get("service") for name, args, _ in results if name == "query_logs"}
            for name, _, payload in results:
                if name == "get_incident" and "service" in payload and payload["service"] not in queried:
                    queried.add(payload["service"])
                    follow_ups.append(
                        ToolCall(
                            f"call_logs_{payload['id']}",
                            "query_logs",
                            {"service": payload["service"], "window": self.log_window, "level": "WARN"},
                        )
                    )
            if follow_ups:
                return LLMResponse(None, follow_ups)

        return LLMResponse(self._compose_answer(question, results))

    def _compose_answer(self, question: str, results: list[tuple[str, dict, dict]]) -> str:
        searches = [p.get("results", []) for name, _, p in results if name == "search_runbooks"]
        incidents = [p for name, _, p in results if name == "get_incident" and "error" not in p]
        logs = [p for name, _, p in results if name == "query_logs" and "error" not in p]
        if not searches or not searches[0]:
            return "I could not find a relevant runbook for this incident. Escalate to the service owner."

        first = searches[0]
        top = first[0]
        by_cite = {r["cite"]: r for hits in searches for r in hits}
        lines = [f"**Likely issue:** {top['title']} {top['cite']}."]
        related = list(dict.fromkeys(r["runbook_id"] for r in first[:3] if r["runbook_id"] != top["runbook_id"]))
        if related:
            rel = next(r for r in first if r["runbook_id"] == related[0])
            lines.append(f"**Also consider:** {rel['title']} {rel['cite']}.")

        for inc in incidents:
            lines.append(
                f"**Incident {inc['id']}** ({inc['severity']}, {inc['status']}): {inc['title']} - {inc['summary']}"
            )
        for log in logs:
            if log["count"]:
                head = log["top_messages"][0]
                lines.append(
                    f"**Log evidence** (`{log['service']}`, last {log['window']}, >= {log['min_level']}): "
                    f'{log["count"]} events; most frequent: "{head["message"]}" x{head["n"]}.'
                )
            else:
                lines.append(
                    f"**Log evidence** (`{log['service']}`, last {log['window']}): no events at >= {log['min_level']}."
                )

        for slug, heading, n in ANSWER_PLAN:
            section = by_cite.get(f"[{top['runbook_id']}#{slug}]")
            if not section:
                continue
            lines.append(f"**{heading}:**")
            lines += [f"- {unit.rstrip('.')}. {section['cite']}" for unit in _best_units(question, section["text"], n)]
        return "\n".join(lines)


# --------------------------------------------------------------------------- OpenAI / Azure


class OpenAIProvider:  # pragma: no cover - requires network and credentials
    def __init__(self, model: str | None = None, temperature: float = 0.0) -> None:
        try:
            import openai
        except ImportError as exc:
            raise RuntimeError("Install the optional extra: pip install -e '.[openai]'") from exc
        if os.getenv("AZURE_OPENAI_ENDPOINT"):
            self.client = openai.AzureOpenAI(
                azure_endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
                api_key=os.getenv("AZURE_OPENAI_API_KEY"),
                api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-10-21"),
            )
            self.model = model or os.environ.get("AZURE_OPENAI_CHAT_DEPLOYMENT", "gpt-4o-mini")
            self.name = f"azure-openai:{self.model}"
        else:
            self.client = openai.OpenAI()
            self.model = model or os.getenv("OPENAI_CHAT_MODEL", "gpt-4o-mini")
            self.name = f"openai:{self.model}"
        self.temperature = temperature

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None) -> LLMResponse:
        kwargs: dict[str, Any] = {"model": self.model, "messages": messages, "temperature": self.temperature}
        if tools:
            kwargs["tools"] = tools
        msg = self.client.chat.completions.create(**kwargs).choices[0].message
        calls = [
            ToolCall(tc.id, tc.function.name, json.loads(tc.function.arguments or "{}"))
            for tc in (msg.tool_calls or [])
        ]
        return LLMResponse(msg.content, calls)


def get_provider(name: str) -> LLMProvider:
    name = name.lower()
    if name == "mock":
        return MockProvider()
    if name in {"openai", "azure", "azure-openai"}:
        return OpenAIProvider()
    raise ValueError(f"Unknown LLM provider '{name}'. Use 'mock', 'openai' or 'azure'.")
