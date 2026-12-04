---
id: node-disk-pressure
title: Node disk pressure and full volumes
service: kubernetes
severity: SEV3
tags: disk, diskpressure, volume, storage, eviction, nodes
---
# Node disk pressure and full volumes

## Symptoms
- Nodes report the `DiskPressure=True` condition and the kubelet evicts pods.
- Alert `NodeFilesystemAlmostFull` fires when free space is below 10%.
- Applications log `No space left on device` (ENOSPC).

## Diagnosis
1. Find the largest directories with `du -xh /var/lib --max-depth=2 | sort -h | tail`.
2. Check container log size; a chatty container without log rotation can fill `/var/log/pods`.
3. Check for unused images with `crictl images` and dangling volumes.
4. For a PostgreSQL volume, check whether WAL archiving is failing, which causes `pg_wal` to grow without bound.

## Mitigation
- Prune unused images with `crictl rmi --prune`.
- Cordon the node with `kubectl cordon <node>` and drain it if space cannot be freed quickly.
- Expand the persistent volume by editing the PVC size; the storage class supports online expansion.
- Fix log rotation by setting `containerLogMaxSize: 50Mi` in the kubelet config.

## Escalation
- Page the Platform on-call if more than 2 nodes have disk pressure at the same time.
