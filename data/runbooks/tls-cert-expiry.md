---
id: tls-cert-expiry
title: TLS certificate expiry
service: api-gateway
severity: SEV1
tags: tls, certificate, ssl, expiry, cert-manager
---
# TLS certificate expiry

## Symptoms
- Alert `CertExpiringSoon` fires when a certificate expires in less than 14 days; `CertExpiryCritical` fires at 72 hours.
- Clients fail with `x509: certificate has expired or is not yet valid` or browsers show `NET::ERR_CERT_DATE_INVALID`.
- Synthetic probes against `api.lumora.example` fail the TLS handshake.

## Diagnosis
1. Check the expiry date with `openssl s_client -connect api.lumora.example:443 -servername api.lumora.example | openssl x509 -noout -enddate`.
2. List cert-manager certificates with `kubectl get certificates -A` and look for `READY=False`.
3. Inspect the ACME order with `kubectl describe order -n gateway`; a failed DNS-01 challenge is the most common cause.
4. Confirm the DNS provider API token used by cert-manager has not been rotated or revoked.

## Mitigation
- Force renewal with `cmctl renew api-gateway-tls -n gateway`.
- If ACME is blocked, upload the emergency certificate stored in the vault path `secret/tls/emergency` to the gateway.
- After renewal, restart gateway pods so that the new secret is loaded: `kubectl rollout restart deploy/api-gateway -n gateway`.

## Escalation
- An expired public certificate is always SEV1; page the Platform on-call.
- Notify the Security team if the emergency certificate was used.
