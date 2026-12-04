---
id: deployment-rollback
title: Rolling back a bad deployment
service: all
severity: SEV2
tags: deploy, rollback, release, canary, argo
---
# Rolling back a bad deployment

## Symptoms
- Error rate or latency regresses within 30 minutes of a release.
- The canary analysis in Argo Rollouts reports a failed `success-rate` metric.
- New error signatures appear that were not present before the release.

## Diagnosis
1. Find the release time with `argocd app history <app>` and compare it with the regression start.
2. Diff the release with `git log --oneline <prev_sha>..<new_sha>` to find risky changes such as schema migrations.
3. Check whether the release included a database migration; migrations may not be backward compatible.

## Mitigation
- Abort a canary with `kubectl argo rollouts abort <rollout>`; traffic returns to the stable version.
- Roll back a full release with `argocd app rollback <app> <history_id>`.
- If a migration is not backward compatible, do not roll back the code alone; apply the documented down-migration first.
- Freeze further deploys by setting the `deploy-freeze` label on the service.

## Escalation
- Inform the release owner and record the rollback in the incident timeline.
