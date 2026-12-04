"""MCP server (official ``mcp`` Python SDK 2.x, ``MCPServer``) exposing the triage tools.

Run over stdio (default, for Claude Desktop / VS Code / any MCP client)::

    python -m triage.mcp_server
    # or: triage serve-mcp
"""

from __future__ import annotations

from functools import lru_cache

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from triage.tools import Toolbox

READ_ONLY = ToolAnnotations(readOnlyHint=True, idempotentHint=True, openWorldHint=False)


def create_server(toolbox: Toolbox | None = None) -> MCPServer:
    @lru_cache(maxsize=1)
    def tb() -> Toolbox:
        return toolbox or Toolbox.from_settings()

    server = MCPServer(
        "incident-triage",
        instructions=(
            "Tools for triaging production incidents of the Lumora Commerce platform: search runbooks, "
            "query service logs and fetch incident records. Cite runbook sections using their `cite` field."
        ),
        version="0.1.0",
        log_level="WARNING",
    )

    @server.tool(annotations=READ_ONLY)
    def search_runbooks(query: str, k: int = 5) -> str:
        """Hybrid BM25 + dense search over runbooks. Returns sections with a `cite` field like
        [runbook-id#section] to use in answers."""
        return tb().dispatch("search_runbooks", {"query": query, "k": k})

    @server.tool(annotations=READ_ONLY)
    def query_logs(service: str, window: str = "1h", level: str = "ERROR") -> str:
        """Aggregate logs for a service over a look-back window (15m, 1h, 24h, 7d) at the given
        level or more severe (DEBUG < INFO < WARN < ERROR < FATAL)."""
        return tb().dispatch("query_logs", {"service": service, "window": window, "level": level})

    @server.tool(annotations=READ_ONLY)
    def get_incident(incident_id: str) -> str:
        """Fetch an incident record by id, e.g. INC-1001."""
        return tb().dispatch("get_incident", {"incident_id": incident_id})

    return server


def main() -> None:
    create_server().run("stdio")


if __name__ == "__main__":
    main()
