---
id: auth-token-validation-failures
title: Auth token validation failures
service: auth-service
severity: SEV1
tags: auth, jwt, jwks, login, 401, signing-key
---
# Auth token validation failures

## Symptoms
- A sudden spike in HTTP 401 responses across all APIs, with logs showing `invalid signature` or `kid not found in JWKS`.
- Users are logged out and cannot log back in.
- The spike begins right after a signing key rotation.

## Diagnosis
1. Fetch the published key set with `curl https://auth.lumora.example/.well-known/jwks.json` and check that the active `kid` is listed.
2. Compare the `kid` in a failing token header with the JWKS; decode the header with `jwt decode`.
3. Check the JWKS cache TTL in the API gateway; the default is 10 minutes, so new keys can appear late.
4. Check clock skew between auth-service nodes; tokens with `nbf` in the future are rejected.

## Mitigation
- Republish the previous signing key in the JWKS so that both old and new keys validate during the overlap window.
- Flush the gateway JWKS cache with `POST /admin/jwks/refresh`.
- Follow the rule: publish a new key 24 hours before it is used for signing.

## Escalation
- Login outages are SEV1; page the Identity on-call and the incident commander.
