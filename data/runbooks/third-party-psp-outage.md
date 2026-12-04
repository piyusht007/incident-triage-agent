---
id: third-party-psp-outage
title: Third-party payment provider outage
service: payments-api
severity: SEV1
tags: psp, payment-provider, outage, failover, acquirer
---
# Third-party payment provider outage

## Symptoms
- payments-api logs show `psp-gateway timeout after 3000ms` or `PSP returned 502`.
- The authorization success rate for one provider falls below 90% while other providers are healthy.
- The provider's public status page reports degraded performance.

## Diagnosis
1. Compare authorization success rate per provider on the "Payments / Providers" dashboard.
2. Confirm that the issue is external: our outbound requests reach the provider but responses are slow or failing.
3. Check whether the failures are limited to one card network or one region.

## Mitigation
- Shift traffic to the secondary provider with `paymentsctl routing set --primary psp-b --weight 100`.
- Enable the `payments.psp_fast_fail` flag so that slow calls fail at 1500 ms instead of 3000 ms.
- Queue non-urgent captures for later retry; authorizations must be processed in real time.
- Do not retry declined authorizations on another provider without customer action.

## Escalation
- Open a ticket with the provider's priority support line and record the ticket number.
- Declare SEV1 if card authorizations fail for more than 10% of checkouts.
