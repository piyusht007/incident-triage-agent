"""Synthetic SQLite log + incident store for the fictional "Lumora Commerce" platform.

The dataset is fully deterministic (fixed seed and a fixed ``DATASET_NOW`` anchor) so
time-window queries such as ``window="1h"`` return the same rows on every machine.
"""

from __future__ import annotations

import random
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

DATASET_NOW = datetime(2026, 3, 15, 12, 0, tzinfo=timezone.utc)
LEVELS = ("DEBUG", "INFO", "WARN", "ERROR", "FATAL")
SERVICES = (
    "api-gateway",
    "auth-service",
    "billing-cron",
    "checkout-web",
    "inventory-service",
    "ledger-consumer",
    "notification-service",
    "orders-worker",
    "payments-api",
    "postgres",
    "redis",
    "search-service",
    "webhook-dispatcher",
)
MAX_WINDOW = timedelta(days=30)

SCHEMA = """
CREATE TABLE IF NOT EXISTS logs (
    id INTEGER PRIMARY KEY,
    ts TEXT NOT NULL,
    service TEXT NOT NULL,
    level TEXT NOT NULL,
    message TEXT NOT NULL,
    trace_id TEXT,
    incident_id TEXT
);
CREATE INDEX IF NOT EXISTS idx_logs_service_ts ON logs(service, ts);
CREATE TABLE IF NOT EXISTS incidents (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    service TEXT NOT NULL,
    severity TEXT NOT NULL,
    status TEXT NOT NULL,
    started_at TEXT NOT NULL,
    resolved_at TEXT,
    summary TEXT NOT NULL,
    runbook_id TEXT
);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""

# (id, title, service, severity, status, started minutes before now, duration minutes,
#  runbook, summary, error messages, warn messages)
INCIDENTS = [
    (
        "INC-1001",
        "Checkout payments slow",
        "payments-api",
        "SEV2",
        "active",
        45,
        None,
        "payments-api-latency",
        "p99 of POST /v1/charges at 1.4s; PSP span dominates.",
        ["psp-gateway timeout after 3000ms", "p99 latency 1420ms exceeds SLO 800ms"],
        ["slow downstream call psp-gateway 2400ms"],
    ),
    (
        "INC-1002",
        "Order confirmations delayed",
        "orders-worker",
        "SEV2",
        "active",
        30,
        None,
        "orders-queue-backlog",
        "orders.created queue depth 72k, oldest message 11 minutes.",
        ["ack timeout on orders.created", "consumer prefetch exhausted"],
        ["queue depth 72000 above threshold 50000"],
    ),
    (
        "INC-1003",
        "api.lumora.example TLS handshake failures",
        "api-gateway",
        "SEV1",
        "resolved",
        2880,
        95,
        "tls-cert-expiry",
        "Public certificate expired; DNS-01 challenge failed after DNS token rotation.",
        ["x509: certificate has expired or is not yet valid", "acme: DNS-01 challenge failed"],
        ["certificate api-gateway-tls expires in 2 days"],
    ),
    (
        "INC-1004",
        "Database writes failing",
        "postgres",
        "SEV1",
        "resolved",
        4320,
        18,
        "postgres-failover",
        "Primary host lost; Patroni promoted pg-replica-1.",
        ["FATAL: the database system is in recovery mode", "could not connect to server: Connection refused"],
        ["patroni: no leader key in etcd"],
    ),
    (
        "INC-1005",
        "Users logged out after key rotation",
        "auth-service",
        "SEV1",
        "resolved",
        1440,
        40,
        "auth-token-validation-failures",
        "New signing key used before JWKS propagation; 401 spike.",
        ["token validation failed: kid not found in JWKS", "invalid signature"],
        ["jwks cache refresh pending"],
    ),
    (
        "INC-1006",
        "Too many clients on primary",
        "postgres",
        "SEV2",
        "active",
        20,
        None,
        "postgres-connection-exhaustion",
        "Connection slots exhausted after orders-worker scale-out.",
        ["FATAL: sorry, too many clients already", "remaining connection slots are reserved"],
        ["pgbouncer cl_waiting=180"],
    ),
    (
        "INC-1007",
        "Session cache evictions",
        "redis",
        "SEV2",
        "resolved",
        600,
        55,
        "redis-memory-pressure",
        "Unbounded list key without TTL filled the session cache.",
        ["OOM command not allowed when used memory > 'maxmemory'"],
        ["evicted_keys rising: 12000/min", "used_memory at 94% of maxmemory"],
    ),
    (
        "INC-1008",
        "Ledger balances stale",
        "ledger-consumer",
        "SEV2",
        "active",
        25,
        None,
        "kafka-consumer-lag",
        "ledger-consumer lag 240k on payments.events; repeated rebalances.",
        ["Attempt to heartbeat failed since group is rebalancing", "max.poll.interval.ms exceeded"],
        ["consumer lag 240000 on payments.events"],
    ),
    (
        "INC-1009",
        "Nightly invoices missing",
        "billing-cron",
        "SEV2",
        "resolved",
        600,
        120,
        "cron-job-missed",
        "billing-invoice-run skipped: previous run held the advisory lock.",
        ["lock not acquired: billing advisory lock held", "BillingRunMissed: no success ping in 26h"],
        ["cronjob billing-invoice-run skipped: concurrencyPolicy Forbid"],
    ),
    (
        "INC-1010",
        "Merchant webhooks failing",
        "webhook-dispatcher",
        "SEV3",
        "active",
        50,
        None,
        "webhook-delivery-failures",
        "Delivery success rate 88%; failures concentrated on 3 merchants.",
        ["context deadline exceeded delivering payment.succeeded", "TLS handshake timeout to merchant endpoint"],
        ["retry queue depth 8200"],
    ),
    (
        "INC-1011",
        "Search results outdated",
        "search-service",
        "SEV3",
        "resolved",
        2000,
        70,
        "search-index-lag",
        "Bulk write rejections while a full reindex was running.",
        ["es_rejected_execution_exception on bulk write"],
        ["search_index_lag_seconds=1300"],
    ),
    (
        "INC-1012",
        "Password reset emails bouncing",
        "notification-service",
        "SEV3",
        "active",
        15,
        None,
        "email-delivery-bounces",
        "Hard bounces at 9% from one mailbox provider.",
        ["550 5.7.1 message rejected"],
        ["421 4.7.0 try again later"],
    ),
]

BACKGROUND_INFO = [
    "request completed",
    "health check ok",
    "cache refresh complete",
    "processed batch",
    "config reloaded",
]
BACKGROUND_WARN = ["slow request 900ms", "retrying transient error", "connection reset by peer"]


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def seed_database(db_path: Path, seed: int = 7, days: int = 3) -> dict:
    """(Re)create the synthetic database. Returns row counts."""
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    rng = random.Random(seed)
    rows: list[tuple] = []

    start = DATASET_NOW - timedelta(days=days)
    for service in SERVICES:
        t = start + timedelta(seconds=rng.randint(0, 600))
        while t < DATASET_NOW:
            level, message = ("INFO", rng.choice(BACKGROUND_INFO))
            if rng.random() < 0.05:
                level, message = ("WARN", rng.choice(BACKGROUND_WARN))
            rows.append((_iso(t), service, level, message, f"{rng.getrandbits(64):016x}", None))
            t += timedelta(seconds=rng.randint(300, 900))

    incident_rows = []
    for inc_id, title, service, sev, status, ago, duration, runbook, summary, errors, warns in INCIDENTS:
        started = DATASET_NOW - timedelta(minutes=ago)
        ended = started + timedelta(minutes=duration) if duration else DATASET_NOW
        incident_rows.append(
            (inc_id, title, service, sev, status, _iso(started), _iso(ended) if duration else None, summary, runbook)
        )
        t = started
        while t < ended:
            if rng.random() < 0.75:
                level, message = "ERROR", rng.choice(errors)
            else:
                level, message = "WARN", rng.choice(warns)
            rows.append((_iso(t), service, level, message, f"{rng.getrandbits(64):016x}", inc_id))
            t += timedelta(seconds=rng.randint(20, 90))

    rows.sort(key=lambda r: (r[0], r[1]))
    with sqlite3.connect(db_path) as conn:
        conn.executescript(SCHEMA)
        conn.executemany(
            "INSERT INTO logs (ts, service, level, message, trace_id, incident_id) VALUES (?,?,?,?,?,?)", rows
        )
        conn.executemany("INSERT INTO incidents VALUES (?,?,?,?,?,?,?,?,?)", incident_rows)
        conn.execute("INSERT INTO meta VALUES ('dataset_now', ?)", (_iso(DATASET_NOW),))
    return {"logs": len(rows), "incidents": len(incident_rows)}


def parse_window(window: str) -> timedelta:
    match = re.fullmatch(r"\s*(\d+)\s*([smhd])\s*", window.lower())
    if not match:
        raise ValueError(f"Invalid window '{window}'. Use e.g. '15m', '1h', '24h', '7d'.")
    value, unit = int(match.group(1)), match.group(2)
    delta = {
        "s": timedelta(seconds=value),
        "m": timedelta(minutes=value),
        "h": timedelta(hours=value),
        "d": timedelta(days=value),
    }[unit]
    if delta <= timedelta(0) or delta > MAX_WINDOW:
        raise ValueError(f"Window must be between 1s and {MAX_WINDOW.days}d.")
    return delta


class LogStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        if not self.db_path.exists():
            seed_database(self.db_path)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(f"file:{self.db_path.as_posix()}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        return conn

    def now(self) -> datetime:
        with self._connect() as conn:
            row = conn.execute("SELECT value FROM meta WHERE key = 'dataset_now'").fetchone()
        return datetime.strptime(row["value"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)

    def query_logs(self, service: str, window: str = "1h", level: str = "ERROR", limit: int = 10) -> dict:
        """Return log statistics and samples at ``level`` or more severe within ``window``."""
        service = service.strip().lower()
        if service not in SERVICES:
            raise ValueError(f"Unknown service '{service}'. Known services: {', '.join(SERVICES)}")
        level = level.strip().upper()
        if level == "WARNING":
            level = "WARN"
        if level not in LEVELS:
            raise ValueError(f"Unknown level '{level}'. Use one of {', '.join(LEVELS)}")
        levels = LEVELS[LEVELS.index(level) :]
        now = self.now()
        since = now - parse_window(window)
        placeholders = ",".join("?" * len(levels))
        params = (service, _iso(since), _iso(now), *levels)
        where = f"service = ? AND ts > ? AND ts <= ? AND level IN ({placeholders})"
        with self._connect() as conn:
            total = conn.execute(f"SELECT count(*) FROM logs WHERE {where}", params).fetchone()[0]
            top = conn.execute(
                f"SELECT message, level, count(*) AS n, min(ts) AS first_seen, max(ts) AS last_seen "
                f"FROM logs WHERE {where} GROUP BY message, level ORDER BY n DESC, message LIMIT 5",
                params,
            ).fetchall()
            samples = conn.execute(
                f"SELECT ts, level, message, trace_id, incident_id FROM logs WHERE {where} ORDER BY ts DESC LIMIT ?",
                (*params, limit),
            ).fetchall()
        return {
            "service": service,
            "window": window,
            "min_level": level,
            "from": _iso(since),
            "to": _iso(now),
            "count": total,
            "top_messages": [dict(r) for r in top],
            "samples": [dict(r) for r in samples],
        }

    def get_incident(self, incident_id: str) -> dict:
        incident_id = incident_id.strip().upper()
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM incidents WHERE id = ?", (incident_id,)).fetchone()
            if row is None:
                raise ValueError(f"Incident '{incident_id}' not found")
            stats = conn.execute(
                "SELECT level, count(*) AS n FROM logs WHERE incident_id = ? GROUP BY level", (incident_id,)
            ).fetchall()
        incident = dict(row)
        incident["log_counts"] = {r["level"]: r["n"] for r in stats}
        return incident

    def list_incidents(self, status: str | None = None) -> list[dict]:
        sql = "SELECT id, title, service, severity, status, started_at FROM incidents"
        params: tuple = ()
        if status:
            sql += " WHERE status = ?"
            params = (status,)
        with self._connect() as conn:
            return [dict(r) for r in conn.execute(sql + " ORDER BY id", params).fetchall()]
