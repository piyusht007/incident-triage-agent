---
id: orders-queue-backlog
title: Orders queue backlog
service: orders-worker
severity: SEV2
tags: queue, backlog, rabbitmq, consumers, orders
---
# Orders queue backlog

## Symptoms
- The `orders.created` RabbitMQ queue depth exceeds 50,000 messages, or the oldest message age is above 5 minutes.
- Alert `OrdersQueueDepthHigh` fires; customers receive order confirmation emails late.
- orders-worker logs show `consumer prefetch exhausted` or `ack timeout`.

## Diagnosis
1. Compare publish rate versus ack rate on the "Orders / Queue" dashboard; a backlog grows when ack rate is lower.
2. Check consumer count with `rabbitmqctl list_queues name messages consumers`; the expected count is 24 consumers.
3. Inspect a sample of messages for poison payloads that are redelivered repeatedly (`redelivered=true`).
4. Check downstream latency of the inventory-service reservation call, the slowest step in order processing.

## Mitigation
- Scale orders-worker with `kubectl scale deploy/orders-worker -n orders --replicas=24`.
- Move poison messages to the `orders.created.dlq` dead-letter queue after 5 redeliveries.
- Raise consumer prefetch from 10 to 50 only if the worker CPU is below 60%.
- Do not purge the queue: every message is a paid order.

## Escalation
- Page the Orders team if the oldest message age exceeds 30 minutes.
- Inform Customer Support when confirmation emails are delayed more than 1 hour.
