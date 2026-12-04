import json
from datetime import timedelta

import pytest

from triage.logs_db import LogStore, parse_window, seed_database


def test_parse_window():
    assert parse_window("15m") == timedelta(minutes=15)
    assert parse_window("24h") == timedelta(hours=24)
    for bad in ["", "1y", "0m", "31d", "abc"]:
        with pytest.raises(ValueError):
            parse_window(bad)


def test_seed_is_deterministic(tmp_path):
    a = seed_database(tmp_path / "a.db")
    b = seed_database(tmp_path / "b.db")
    assert a == b
    assert a["incidents"] == 12
    assert LogStore(tmp_path / "a.db").query_logs("redis", "7d", "INFO") == LogStore(tmp_path / "b.db").query_logs(
        "redis", "7d", "INFO"
    )


def test_query_logs_active_incident(toolbox):
    out = toolbox.query_logs("payments-api", "1h", "ERROR")
    assert out["count"] > 0
    assert {m["level"] for m in out["top_messages"]} == {"ERROR"}
    assert any("psp-gateway timeout" in m["message"] for m in out["top_messages"])
    assert len(out["samples"]) <= 10


def test_level_is_minimum_severity(toolbox):
    errors = toolbox.query_logs("payments-api", "1h", "ERROR")["count"]
    warns = toolbox.query_logs("payments-api", "1h", "warning")["count"]
    assert warns > errors


def test_window_scopes_results(toolbox):
    assert toolbox.query_logs("redis", "15m", "ERROR")["count"] == 0  # INC-1007 resolved hours ago
    assert toolbox.query_logs("redis", "24h", "ERROR")["count"] > 0


def test_get_incident(toolbox):
    inc = toolbox.get_incident("inc-1003")
    assert inc["service"] == "api-gateway"
    assert inc["runbook_id"] == "tls-cert-expiry"
    assert inc["log_counts"]["ERROR"] > 0


def test_dispatch_returns_errors_as_json(toolbox):
    assert "Unknown service" in json.loads(toolbox.dispatch("query_logs", {"service": "mainframe"}))["error"]
    assert "not found" in json.loads(toolbox.dispatch("get_incident", {"incident_id": "INC-9"}))["error"]
    assert "unknown tool" in json.loads(toolbox.dispatch("rm_rf", {}))["error"]
    assert "error" in json.loads(toolbox.dispatch("query_logs", {"service": "redis", "window": "forever"}))


def test_db_is_opened_read_only(toolbox):
    import sqlite3

    with pytest.raises(sqlite3.OperationalError), toolbox.logs._connect() as conn:
        conn.execute("DELETE FROM logs")
