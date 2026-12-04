---
id: secrets-rotation-failure
title: Secret rotation failure
service: all
severity: SEV2
tags: secrets, rotation, credentials, vault, password
---
# Secret rotation failure

## Symptoms
- Services log `password authentication failed for user` or `401 invalid client credentials` right after a scheduled rotation.
- The rotation job `secrets-rotator` reports a partial failure.
- Only pods started before the rotation keep working, or only new pods work.

## Diagnosis
1. Check the rotation job logs for the secret name and the step that failed.
2. Compare the secret version mounted in the pod with the latest version in the vault.
3. Check whether the database role password was changed but the secret was not updated, or the reverse.

## Mitigation
- Use dual credentials: re-enable the previous credential version, which stays valid for 24 hours after rotation.
- Restart pods so that they load the latest secret version: `kubectl rollout restart deploy/<name>`.
- Re-run rotation only after both the provider side and the vault side are consistent.

## Escalation
- Page the Security on-call if a credential may have leaked or rotation fails twice in a row.
