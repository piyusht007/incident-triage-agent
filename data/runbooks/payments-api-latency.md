---
id: payments-api-latency
title: Payments API high latency
service: payments-api
severity: SEV2
tags: latency, p99, slo, payments, charges
---
# Payments API high latency

## Symptoms
- p99 latency of `POST /v1/charges` is above 800 ms for 10 minutes; the SLO is 99% of charge requests under 800 ms.
- Alert `PaymentsLatencyP99High` fires in the #inc-payments channel.
- Checkout conversion drops and customers report a spinning "Pay now" button.

## Diagnosis
1. Open the Grafana dashboard "Payments / Latency" and split p99 by downstream dependency.
2. If `psp-gateway` span time dominates, the external payment service provider is slow; follow the third-party PSP outage runbook.
3. If `postgres` span time dominates, check pool saturation with `SELECT count(*) FROM pg_stat_activity WHERE state = 'active';`.
4. Check for a recent deploy with `kubectl rollout history deploy/payments-api -n payments`.
5. Look for JVM GC pauses longer than 200 ms in the runtime metrics panel.

## Mitigation
- Scale out with `kubectl scale deploy/payments-api -n payments --replicas=12`; the default replica count is 6.
- Enable the `payments.psp_fast_fail` feature flag to cap PSP calls at 1500 ms.
- If a deploy in the last 2 hours correlates with the regression, roll it back.
- Shed non-critical load by pausing the saved-card refresh job.

## Escalation
- Page the Payments secondary on-call after 30 minutes without improvement.
- Declare SEV1 if p99 exceeds 3 seconds or the charge error rate exceeds 5%.
