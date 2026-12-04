---
id: postgres-connection-exhaustion
title: PostgreSQL connection exhaustion
service: postgres
severity: SEV2
tags: database, postgres, connections, pgbouncer, pool
---
# PostgreSQL connection exhaustion

## Symptoms
- Applications log `FATAL: sorry, too many clients already` or `remaining connection slots are reserved`.
- PgBouncer shows `cl_waiting` above 100 on the "Database / Pools" dashboard.
- Latency rises across services that share the `app_rw` pool.

## Diagnosis
1. Count connections per application with `SELECT application_name, count(*) FROM pg_stat_activity GROUP BY 1 ORDER BY 2 DESC;`.
2. Look for sessions stuck `idle in transaction` for more than 60 seconds; they hold connections and locks.
3. Check whether a service bypasses PgBouncer and connects directly to port 5432.
4. Compare the pod count of each service to its per-pod pool size; a scale-out can multiply connections.

## Mitigation
- Terminate idle-in-transaction sessions with `SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE state = 'idle in transaction' AND state_change < now() - interval '5 minutes';`.
- Lower the per-pod pool size of the offending service from 20 to 5 and redeploy.
- Set `idle_in_transaction_session_timeout = '60s'` for the application role.
- Do not raise `max_connections` above 500 without DBA approval; it increases memory pressure.

## Escalation
- Page the DBA on-call if connection usage stays above 90% for 15 minutes.
