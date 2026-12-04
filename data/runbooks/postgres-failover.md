---
id: postgres-failover
title: PostgreSQL primary failover
service: postgres
severity: SEV1
tags: database, postgres, failover, patroni, primary
---
# PostgreSQL primary failover

## Symptoms
- Applications log `FATAL: the database system is in recovery mode` or `could not connect to server: Connection refused`.
- Patroni reports no leader, or the leader key in etcd changed unexpectedly.
- Write requests fail across payments-api, orders-worker and auth-service at the same time.

## Diagnosis
1. Run `patronictl -c /etc/patroni.yml list` to see the current leader and replica states.
2. Check whether the old primary host is reachable; a network partition can cause a split-brain risk.
3. Verify replication lag of each replica before promotion; only promote a replica with lag below 16 MB.
4. Check the PgBouncer pool on the `pgbouncer` service to see whether it points at the old primary.

## Mitigation
- Perform a controlled switchover with `patronictl switchover --candidate pg-replica-1 --force`.
- If Patroni cannot elect a leader, fence the old primary before running `patronictl failover`.
- Reload PgBouncer with `RELOAD;` on the admin console so that clients follow the new primary.
- Keep the old primary fenced until a DBA has rebuilt it with `pg_rewind`.

## Escalation
- Database failover is SEV1; page the DBA on-call and the incident commander.
- Expect up to 30 seconds of write unavailability during a healthy switchover.
