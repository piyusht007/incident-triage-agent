---
id: search-index-lag
title: Search index lag
service: search-service
severity: SEV3
tags: search, elasticsearch, indexing, lag, reindex
---
# Search index lag

## Symptoms
- New or updated products take more than 15 minutes to appear in search results.
- Indexing lag metric `search_index_lag_seconds` exceeds 900.
- search-service logs show `es_rejected_execution_exception` from the bulk API.

## Diagnosis
1. Check cluster health with `GET _cluster/health`; a `red` status means unassigned primary shards.
2. Check bulk thread pool rejections with `GET _cat/thread_pool/write?v`.
3. Check the indexing consumer lag on the `catalog.updates` topic.
4. Check whether a full reindex is running at the same time as incremental indexing.

## Mitigation
- Reduce bulk request size from 10 MB to 5 MB to reduce write rejections.
- Temporarily set `refresh_interval` to `30s` on the products index to speed up indexing.
- Pause the full reindex job until the incremental lag recovers.
- Add data nodes if write rejections persist after reducing the bulk size.

## Escalation
- Escalate to the Search team if the cluster status is red for more than 5 minutes.
