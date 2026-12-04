---
id: kubernetes-pod-crashloop
title: Kubernetes pod CrashLoopBackOff
service: kubernetes
severity: SEV3
tags: kubernetes, crashloopbackoff, pods, restarts, probes
---
# Kubernetes pod CrashLoopBackOff

## Symptoms
- Pods are in `CrashLoopBackOff` with a rising restart count.
- Alert `KubePodCrashLooping` fires when a pod restarts more than 3 times in 10 minutes.
- Available replicas fall below the deployment's desired count.

## Diagnosis
1. Read the previous container logs with `kubectl logs <pod> --previous`.
2. Check the exit code with `kubectl describe pod <pod>`; exit code 137 means OOMKilled and exit code 1 is an application error.
3. Check whether a required secret or config map key is missing after a recent change.
4. Check whether the liveness probe is too aggressive, for example `initialDelaySeconds` shorter than the app startup time.

## Mitigation
- Roll back the deployment with `kubectl rollout undo deploy/<name>` if the crash started after a release.
- Increase `initialDelaySeconds` or add a `startupProbe` for slow-starting applications.
- Restore the missing secret from the secret manager and restart the pods.

## Escalation
- Page the owning team if more than 50% of the replicas of a tier-1 service are crash looping.
