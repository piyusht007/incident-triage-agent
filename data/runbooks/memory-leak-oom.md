---
id: memory-leak-oom
title: Memory leak and OOMKilled containers
service: all
severity: SEV3
tags: memory, leak, oom, oomkilled, heap
---
# Memory leak and OOMKilled containers

## Symptoms
- Container memory grows steadily (a saw-tooth pattern) until the pod is `OOMKilled` with exit code 137.
- Restarts happen at regular intervals, for example every 6 hours.
- Latency increases just before each restart because of garbage collection pressure.

## Diagnosis
1. Plot `container_memory_working_set_bytes` for the pod over 24 hours to confirm linear growth.
2. Capture a heap dump before the restart with `jcmd <pid> GC.heap_dump /tmp/heap.hprof` for JVM services or `tracemalloc` snapshots for Python services.
3. Compare the heap dump with one from a healthy pod and look for growing caches or listener collections.
4. Correlate the start of the growth with the release history.

## Mitigation
- Raise the memory limit by 25% as a temporary measure to reduce restart frequency.
- Schedule a rolling restart every 4 hours until the fix ships, using a Kubernetes CronJob.
- Roll back the release that introduced the leak.

## Escalation
- Assign the leak to the owning team with the heap dump attached; it is not an on-call fix.
