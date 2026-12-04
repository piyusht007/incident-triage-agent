---
id: cron-job-missed
title: Scheduled billing job missed or failed
service: billing-cron
severity: SEV2
tags: cron, billing, invoices, scheduled-job, cronjob
---
# Scheduled billing job missed or failed

## Symptoms
- The nightly invoice run did not complete by 03:00 UTC; alert `BillingRunMissed` fires.
- The heartbeat check for `billing-cron` reports no success ping in the last 26 hours.
- Subscription renewals are not charged and invoices are missing.

## Diagnosis
1. Check the Kubernetes CronJob with `kubectl get cronjob billing-invoice-run -n billing` and look at `LAST SCHEDULE`.
2. Check whether `concurrencyPolicy: Forbid` skipped the run because the previous run was still active.
3. Read the job logs for `lock not acquired`; the job takes an advisory lock in PostgreSQL to avoid double billing.
4. Check whether `startingDeadlineSeconds` was exceeded because the cluster was busy.

## Mitigation
- Trigger a manual run with `kubectl create job --from=cronjob/billing-invoice-run billing-manual-run -n billing`.
- Only run it once: the job is idempotent per billing period, but parallel runs can contend on the advisory lock.
- Clear a stale advisory lock with `SELECT pg_advisory_unlock_all();` only after confirming no run is active.

## Escalation
- Notify Finance if invoices are delayed by more than 6 hours.
