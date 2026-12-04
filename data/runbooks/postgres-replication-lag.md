---
id: postgres-replication-lag
title: PostgreSQL replication lag
service: postgres
severity: SEV3
tags: database, postgres, replication, lag, replica, wal
---
# PostgreSQL replication lag

## Symptoms
- Alert `PostgresReplicaLagHigh` fires when replay lag exceeds 30 seconds on any replica.
- Read-after-write inconsistencies: customers do not see an order they just placed.
- Replica logs show `requested WAL segment has already been removed`.

## Diagnosis
1. On the primary, run `SELECT client_addr, replay_lag FROM pg_stat_replication;`.
2. Look for long-running queries on the replica that block WAL replay (`max_standby_streaming_delay`).
3. Check replica disk IOPS; replay is single-threaded and is limited by random read latency.
4. Check for a large batch job on the primary, such as the nightly `billing-cron` invoice run, that generates heavy WAL.

## Mitigation
- Route read-your-writes traffic to the primary by enabling the `db.read_from_primary` flag.
- Cancel blocking queries on the replica with `SELECT pg_cancel_backend(pid);`.
- If the replica fell too far behind and WAL was recycled, rebuild it from a fresh base backup.

## Escalation
- Page the DBA on-call if lag exceeds 5 minutes or a replica must be rebuilt.
