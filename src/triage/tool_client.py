"""Tool clients used by the agent: in-process (fast, for tests/evals) or real MCP over stdio."""

from __future__ import annotations

import os
import sys
from contextlib import AsyncExitStack
from typing import Any, Protocol

from triage.tools import Toolbox


class ToolClient(Protocol):
    async def call(self, name: str, arguments: dict[str, Any]) -> str: ...


class LocalToolClient:
    """Calls the same tool functions as the MCP server, without the transport."""

    def __init__(self, toolbox: Toolbox) -> None:
        self.toolbox = toolbox

    async def call(self, name: str, arguments: dict[str, Any]) -> str:
        return self.toolbox.dispatch(name, arguments)


class MCPToolClient:
    """Spawns ``python -m triage.mcp_server`` and talks to it over MCP stdio."""

    def __init__(self, command: str | None = None, args: list[str] | None = None) -> None:
        self.command = command or sys.executable
        self.args = args or ["-m", "triage.mcp_server"]
        self._stack: AsyncExitStack | None = None
        self.client = None

    async def __aenter__(self) -> MCPToolClient:
        from mcp import Client, StdioServerParameters

        params = StdioServerParameters(command=self.command, args=self.args, env=dict(os.environ))
        self._stack = AsyncExitStack()
        self.client = await self._stack.enter_async_context(Client(params))
        return self

    async def __aexit__(self, *exc: object) -> None:
        if self._stack is not None:
            await self._stack.aclose()

    async def list_tools(self) -> list[str]:
        result = await self.client.list_tools()
        return [tool.name for tool in result.tools]

    async def call(self, name: str, arguments: dict[str, Any]) -> str:
        result = await self.client.call_tool(name, arguments)
        return "".join(getattr(block, "text", "") for block in result.content)
