---
id: api-gateway-rate-limiting
title: API gateway 429 rate limiting spike
service: api-gateway
severity: SEV3
tags: rate-limit, 429, throttling, gateway, quota
---
# API gateway 429 rate limiting spike

## Symptoms
- The share of HTTP 429 `Too Many Requests` responses from the api-gateway exceeds 1% of traffic.
- A single API key or tenant dominates request volume on the "Gateway / Top Clients" panel.
- Partners report throttling even though their traffic did not change.

## Diagnosis
1. Identify the top API keys by 429 count with the gateway access log query `status:429 | top api_key`.
2. Check whether the global token bucket was lowered by a config change; the default is 2,000 requests per second per tenant.
3. Distinguish abusive traffic (one IP range, scripted user agent) from legitimate growth.
4. Check whether the rate-limit Redis backend is slow; a slow backend makes the limiter fail closed.

## Mitigation
- Apply a temporary per-key override with `gatewayctl quota set --key <api_key> --rps 5000 --ttl 2h` for legitimate partners.
- Block abusive IP ranges at the WAF instead of the gateway.
- If the limiter backend is degraded, switch the limiter to fail-open mode with the `gateway.ratelimit_fail_open` flag.

## Escalation
- Contact the partner success manager for enterprise tenants that are throttled for more than 30 minutes.
