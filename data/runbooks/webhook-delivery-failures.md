---
id: webhook-delivery-failures
title: Outbound webhook delivery failures
service: webhook-dispatcher
severity: SEV3
tags: webhooks, delivery, retries, merchants, callbacks
---
# Outbound webhook delivery failures

## Symptoms
- The webhook success rate falls below 95% on the "Webhooks / Delivery" dashboard.
- Merchants report missing `payment.succeeded` events.
- webhook-dispatcher logs show `context deadline exceeded` or `TLS handshake timeout` for merchant endpoints.

## Diagnosis
1. Check whether failures are concentrated on a few merchant endpoints or are global.
2. If global, check egress NAT gateway port allocation errors and outbound DNS.
3. If concentrated, the merchant endpoint is down or slow; the dispatcher timeout is 10 seconds.
4. Check the retry queue depth; retries use exponential backoff for up to 72 hours.

## Mitigation
- Disable delivery to a persistently failing endpoint after 24 hours of failures and email the merchant.
- Scale webhook-dispatcher workers if the retry queue grows while the success rate is healthy.
- Replay missed events with `webhookctl replay --merchant <id> --since <timestamp>`.

## Escalation
- Escalate to the Payments team if `payment.succeeded` events are delayed for more than 15 minutes globally.
