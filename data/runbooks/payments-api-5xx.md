---
id: payments-api-5xx
title: Payments API elevated 5xx error rate
service: payments-api
severity: SEV1
tags: errors, 5xx, availability, payments
---
# Payments API elevated 5xx error rate

## Symptoms
- HTTP 5xx ratio on the payments-api ingress is above 2% over a 5 minute window.
- Alert `PaymentsErrorBudgetBurn` reports a fast burn rate of 14x.
- Logs show `NullPointerException in ChargeService.capture` or `503 upstream connect error`.

## Diagnosis
1. Group errors by route and status code on the "Payments / Errors" dashboard.
2. If errors are 503 with `upstream connect error`, pods are failing readiness; run `kubectl get pods -n payments -o wide`.
3. If errors are 500 with a stack trace, correlate the first error timestamp with the deploy timeline.
4. Check whether a single availability zone is affected by filtering on the `zone` label.

## Mitigation
- Roll back the most recent payments-api release if errors began within 15 minutes of a deploy.
- Drain an unhealthy zone by setting its ingress weight to 0 in the traffic manager.
- Enable idempotent retries only for `GET` routes; never retry `POST /v1/charges` blindly because it can double-charge.

## Escalation
- 5xx above 2% on payments is SEV1 by default; page the incident commander immediately.
- Notify the support lead so that the status page is updated within 10 minutes.
