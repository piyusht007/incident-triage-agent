---
id: checkout-web-errors
title: Checkout web frontend errors
service: checkout-web
severity: SEV2
tags: checkout, frontend, javascript, conversion, browser
---
# Checkout web frontend errors

## Symptoms
- The real user monitoring JavaScript error rate on `/checkout` exceeds 3% of sessions.
- Checkout conversion drops by more than 10% compared with the same hour last week.
- checkout-web server logs show `hydration mismatch` or `failed to fetch /api/cart`.

## Diagnosis
1. Group RUM errors by browser and release; a single browser points to a compatibility regression.
2. Check whether the backend `GET /api/cart` endpoint is failing, which is a backend issue rather than a frontend one.
3. Check whether a third-party script, such as the fraud device-fingerprint script, fails to load.
4. Check the CDN for stale assets after a frontend release.

## Mitigation
- Roll back checkout-web to the previous release with the deploy pipeline's one-click rollback.
- Disable the third-party script with the `checkout.fingerprint_enabled` flag if it blocks rendering.
- Enable the lightweight fallback checkout with the `checkout.lite_mode` flag.

## Escalation
- Conversion drops over 25% are SEV1; page the Web Platform on-call and the incident commander.
