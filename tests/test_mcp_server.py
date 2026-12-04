import json
import os

import anyio
from mcp import Client

from triage.mcp_server import create_server
from triage.tool_client import MCPToolClient


def _text(result) -> str:
    return "".join(block.text for block in result.content)


def test_server_exposes_three_read_only_tools(toolbox):
    async def scenario():
        async with Client(create_server(toolbox)) as client:
            return (await client.list_tools()).tools

    by_name = {t.name: t for t in anyio.run(scenario)}
    assert set(by_name) == {"query_logs", "search_runbooks", "get_incident"}
    assert set(by_name["query_logs"].input_schema["properties"]) == {"service", "window", "level"}
    assert by_name["get_incident"].input_schema["required"] == ["incident_id"]
    assert all(t.annotations.read_only_hint for t in by_name.values())


def test_server_tool_calls_in_process(toolbox):
    async def scenario():
        async with Client(create_server(toolbox)) as client:
            search = await client.call_tool("search_runbooks", {"query": "too many clients already"})
            inc = await client.call_tool("get_incident", {"incident_id": "INC-1002"})
            return json.loads(_text(search)), json.loads(_text(inc))

    out, inc = anyio.run(scenario)
    assert out["results"][0]["runbook_id"] == "postgres-connection-exhaustion"
    assert out["results"][0]["cite"].startswith("[postgres-connection-exhaustion#")
    assert inc["service"] == "orders-worker"


def test_stdio_round_trip(settings, monkeypatch):
    """Spawn the real server process and talk MCP over stdio."""
    monkeypatch.setenv("TRIAGE_DB_PATH", str(settings.db_path))
    monkeypatch.setenv("TRIAGE_INDEX_DIR", str(settings.index_dir))
    assert os.environ["TRIAGE_DB_PATH"] == str(settings.db_path)

    async def scenario():
        async with MCPToolClient() as client:
            names = await client.list_tools()
            logs = json.loads(await client.call("query_logs", {"service": "orders-worker", "window": "1h"}))
            bad = json.loads(await client.call("query_logs", {"service": "nope"}))
            return names, logs, bad

    names, logs, bad = anyio.run(scenario)
    assert sorted(names) == ["get_incident", "query_logs", "search_runbooks"]
    assert logs["count"] > 0
    assert "Unknown service" in bad["error"]
