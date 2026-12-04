---
id: redis-memory-pressure
title: Redis memory pressure and evictions
service: redis
severity: SEV2
tags: redis, cache, memory, eviction, maxmemory
---
# Redis memory pressure and evictions

## Symptoms
- `used_memory` is above 90% of `maxmemory` on the session cache cluster.
- `evicted_keys` increases rapidly and users are logged out because sessions are evicted.
- Clients log `OOM command not allowed when used memory > 'maxmemory'`.

## Diagnosis
1. Run `redis-cli INFO memory` and compare `used_memory_human` with `maxmemory_human`.
2. Find large keys with `redis-cli --bigkeys`; a single unbounded list is a common culprit.
3. Check the eviction policy with `CONFIG GET maxmemory-policy`; the session cache must use `volatile-lru`.
4. Check for keys written without a TTL by a recent deploy.

## Mitigation
- Delete or trim the offending big key with `UNLINK`, which frees memory asynchronously.
- Temporarily raise `maxmemory` by at most 20% if the node has free RAM.
- Add a TTL of 24 hours to session keys that were written without expiry.
- Scale the cluster by adding a shard; resharding takes about 20 minutes.

## Escalation
- Page the Platform on-call if evictions log out more than 1% of active users.
