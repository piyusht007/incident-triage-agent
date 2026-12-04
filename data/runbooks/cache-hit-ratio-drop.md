---
id: cache-hit-ratio-drop
title: Cache hit ratio drop and cache stampede
service: redis
severity: SEV3
tags: cache, hit-ratio, stampede, thundering-herd, redis
---
# Cache hit ratio drop and cache stampede

## Symptoms
- Product catalog cache hit ratio falls below 85% (normal is about 97%).
- Database read QPS spikes 5x at the same moment as the drop.
- Many identical cache misses for the same key appear within one second (a thundering herd).

## Diagnosis
1. Check whether a deploy changed the cache key format, for example by adding a version prefix.
2. Look for a mass expiry: many keys created with the same TTL expire together.
3. Check if someone ran `FLUSHDB` on the catalog cache; search the Redis audit log for flush commands.

## Mitigation
- Enable request coalescing (single-flight) with the `catalog.cache_singleflight` flag so only one request rebuilds a key.
- Add TTL jitter of plus or minus 10% to avoid synchronized expiry.
- Warm the cache by running the `catalog-cache-warmer` job before re-enabling full traffic.
- Serve stale content with `stale-while-revalidate` for up to 5 minutes while the cache refills.

## Escalation
- Escalate to the Catalog team if database CPU stays above 80% for more than 10 minutes.
