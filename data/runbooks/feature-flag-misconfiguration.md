---
id: feature-flag-misconfiguration
title: Feature flag misconfiguration
service: all
severity: SEV2
tags: feature-flag, config, toggle, kill-switch, rollout
---
# Feature flag misconfiguration

## Symptoms
- Behavior changes for many users without any deploy.
- The flag service audit log shows a recent change to a flag's targeting rules or percentage rollout.
- Errors are limited to a cohort, for example only EU tenants or only mobile clients.

## Diagnosis
1. List recent flag changes with `flagctl audit --since 2h`.
2. Compare the affected cohort with the flag's targeting rules.
3. Check whether the flag's default value differs between environments (staging versus production).
4. Check whether SDK clients failed to fetch flags and fell back to stale defaults.

## Mitigation
- Revert the flag to its last known good version with `flagctl revert <flag> --to <version>`.
- Use the kill switch for the feature if a revert is not enough.
- Require two-person review for production changes to flags tagged `critical`.

## Escalation
- Notify the flag owner listed in the flag metadata and add the change to the incident timeline.
