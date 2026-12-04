---
id: dns-resolution-failures
title: DNS resolution failures in the cluster
service: coredns
severity: SEV2
tags: dns, coredns, nxdomain, resolution, kubernetes
---
# DNS resolution failures in the cluster

## Symptoms
- Services log `getaddrinfo EAI_AGAIN` or `no such host` for internal names such as `postgres.db.svc.cluster.local`.
- Errors are intermittent and spread across many services at once.
- CoreDNS pods show high CPU or are being OOM killed.

## Diagnosis
1. Check CoreDNS health with `kubectl -n kube-system get pods -l k8s-app=kube-dns`.
2. Test resolution from a debug pod with `nslookup postgres.db.svc.cluster.local`.
3. Look at the CoreDNS request rate; `ndots:5` in pod resolv.conf causes up to 5 extra lookups per external name.
4. Check conntrack table exhaustion on nodes, which drops UDP DNS packets (`nf_conntrack: table full`).

## Mitigation
- Scale CoreDNS with `kubectl -n kube-system scale deploy/coredns --replicas=6`.
- Enable NodeLocal DNSCache to absorb repeated lookups on each node.
- Set `ndots: 2` in the pod dnsConfig for services that mostly call external hosts.

## Escalation
- Page the Platform on-call; cluster-wide DNS failures impact every service.
