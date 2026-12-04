"""Tool-calling triage agent with citation grounding checks."""

from __future__ import annotations

import asyncio
import contextlib
import json
from dataclasses import dataclass, field
from typing import Any

from triage.chunking import CITATION_RE
from triage.llm import LLMProvider
from triage.tool_client import ToolClient
from triage.tools import TOOL_SPECS

SYSTEM_PROMPT = """You are an on-call incident triage assistant for the Lumora Commerce platform.
Process:
1. Always call `search_runbooks` with the symptoms. If an incident id (INC-xxxx) is given, call
   `get_incident`. If a service is known, call `query_logs` to gather evidence.
2. Answer with: the likely issue, log evidence, and concrete next steps.
3. Every runbook-derived statement MUST end with an inline citation copied exactly from the
   `cite` field of a search result, e.g. [payments-api-latency#mitigation].
4. Never invent citations, commands, thresholds or log lines. If the runbooks do not cover the
   situation, say so and recommend escalation."""


@dataclass
class AgentResult:
    question: str
    answer: str
    citations: list[dict[str, Any]]
    retrieved: list[dict[str, Any]]
    tool_trace: list[dict[str, Any]] = field(default_factory=list)
    steps: int = 0

    @property
    def grounded_ratio(self) -> float:
        if not self.citations:
            return 0.0
        return sum(c["grounded"] for c in self.citations) / len(self.citations)


def extract_citations(answer: str, retrieved: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Parse [runbook#section] citations and mark whether each was actually retrieved."""
    known = {(r["runbook_id"], r["section_slug"]) for r in retrieved}
    out = []
    for runbook_id, section in dict.fromkeys(CITATION_RE.findall(answer)):
        out.append({"runbook_id": runbook_id, "section": section, "grounded": (runbook_id, section) in known})
    return out


class TriageAgent:
    def __init__(self, provider: LLMProvider, tools: ToolClient, max_steps: int = 5) -> None:
        self.provider = provider
        self.tools = tools
        self.max_steps = max_steps

    async def run(self, description: str) -> AgentResult:
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": description},
        ]
        trace: list[dict[str, Any]] = []
        retrieved: list[dict[str, Any]] = []
        answer = ""
        steps = 0
        for steps in range(1, self.max_steps + 1):
            tools = TOOL_SPECS if steps < self.max_steps else None
            response = await asyncio.to_thread(self.provider.complete, messages, tools)
            if not response.tool_calls:
                answer = response.content or ""
                break
            messages.append(
                {
                    "role": "assistant",
                    "content": response.content,
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {"name": tc.name, "arguments": json.dumps(tc.arguments)},
                        }
                        for tc in response.tool_calls
                    ],
                }
            )
            for tc in response.tool_calls:
                output = await self.tools.call(tc.name, tc.arguments)
                trace.append({"step": steps, "tool": tc.name, "arguments": tc.arguments, "output_chars": len(output)})
                if tc.name == "search_runbooks":
                    with contextlib.suppress(json.JSONDecodeError):
                        retrieved.extend(json.loads(output).get("results", []))
                messages.append({"role": "tool", "tool_call_id": tc.id, "content": output})

        return AgentResult(
            question=description,
            answer=answer,
            citations=extract_citations(answer, retrieved),
            retrieved=retrieved,
            tool_trace=trace,
            steps=steps,
        )
