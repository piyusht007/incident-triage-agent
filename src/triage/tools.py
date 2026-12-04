"""Tool implementations shared by the MCP server and the in-process agent client."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from triage.config import Settings
from triage.index import load_retriever
from triage.logs_db import SERVICES, LogStore
from triage.retrieval import HybridRetriever

TOOL_SPECS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "search_runbooks",
            "description": (
                "Hybrid (BM25 + dense, RRF-fused) search over operational runbooks. Returns the most relevant "
                "sections with a `cite` field such as [runbook-id#section] that must be used for citations."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Symptoms, error messages or question."},
                    "k": {"type": "integer", "description": "Number of sections to return (1-10).", "default": 5},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "query_logs",
            "description": (
                "Aggregate recent logs for one service: total count, top messages and latest samples at the "
                "given level or more severe."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "service": {"type": "string", "enum": list(SERVICES)},
                    "window": {
                        "type": "string",
                        "description": "Look-back window, e.g. 15m, 1h, 24h, 7d.",
                        "default": "1h",
                    },
                    "level": {
                        "type": "string",
                        "enum": ["DEBUG", "INFO", "WARN", "ERROR", "FATAL"],
                        "default": "ERROR",
                    },
                },
                "required": ["service"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_incident",
            "description": "Fetch an incident record (title, service, severity, status, summary, log counts).",
            "parameters": {
                "type": "object",
                "properties": {"incident_id": {"type": "string", "description": "Incident id, e.g. INC-1001."}},
                "required": ["incident_id"],
            },
        },
    },
]


@dataclass
class Toolbox:
    retriever: HybridRetriever
    logs: LogStore
    default_k: int = 5

    @classmethod
    def from_settings(cls, settings: Settings | None = None, *, mode: str | None = None) -> Toolbox:
        settings = settings or Settings.from_env()
        return cls(load_retriever(settings, mode=mode), LogStore(settings.db_path), settings.top_k)

    def search_runbooks(self, query: str, k: int | None = None) -> dict:
        k = max(1, min(int(k or self.default_k), 10))
        results = self.retriever.search(query, k=k)
        return {"query": query, "results": [r.to_dict() for r in results]}

    def query_logs(self, service: str, window: str = "1h", level: str = "ERROR") -> dict:
        return self.logs.query_logs(service, window, level)

    def get_incident(self, incident_id: str) -> dict:
        return self.logs.get_incident(incident_id)

    def dispatch(self, name: str, arguments: dict[str, Any]) -> str:
        """Run a tool by name and return a JSON string. Errors are returned, not raised,
        so the model can recover (e.g. retry with a valid service name)."""
        handlers = {
            "search_runbooks": self.search_runbooks,
            "query_logs": self.query_logs,
            "get_incident": self.get_incident,
        }
        if name not in handlers:
            return json.dumps({"error": f"unknown tool '{name}'"})
        try:
            return json.dumps(handlers[name](**arguments))
        except (TypeError, ValueError) as exc:
            return json.dumps({"error": str(exc)})
