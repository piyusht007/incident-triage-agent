---
id: kafka-consumer-lag
title: Kafka consumer lag on the ledger stream
service: ledger-consumer
severity: SEV2
tags: kafka, consumer-lag, rebalance, partitions, ledger
---
# Kafka consumer lag on the ledger stream

## Symptoms
- Consumer group `ledger-consumer` lag on the `payments.events` topic exceeds 100,000 messages.
- Merchant balances in the dashboard are stale by several minutes.
- Logs show frequent `Attempt to heartbeat failed since group is rebalancing`.

## Diagnosis
1. Check lag per partition with `kafka-consumer-groups --describe --group ledger-consumer`.
2. If lag is on one partition only, look for a hot key or a poison message on that partition.
3. Frequent rebalances indicate that processing exceeds `max.poll.interval.ms` (300 seconds by default).
4. Check broker health and under-replicated partitions.

## Mitigation
- Reduce `max.poll.records` from 500 to 100 so each poll finishes within the interval.
- Scale consumers up to the partition count; the topic has 48 partitions, so more than 48 consumers will sit idle.
- Skip a poison message only after recording its offset in the incident notes, because the ledger must be reconciled later.

## Escalation
- Page the Ledger team if lag grows for more than 20 minutes or balances are stale for more than 15 minutes.
