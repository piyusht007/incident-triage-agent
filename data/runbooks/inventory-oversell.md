---
id: inventory-oversell
title: Inventory reservation failures and overselling
service: inventory-service
severity: SEV2
tags: inventory, stock, reservation, oversell, locks
---
# Inventory reservation failures and overselling

## Symptoms
- Orders are accepted for items that are out of stock (stock count becomes negative).
- inventory-service logs show `reservation conflict, retrying` or `lock wait timeout exceeded`.
- The reservation p95 latency is above 400 ms during a flash sale.

## Diagnosis
1. Query items with negative stock: `SELECT sku, available FROM stock WHERE available < 0;`.
2. Check whether reservations use the row-level `SELECT ... FOR UPDATE` path or the cached fast path.
3. Check whether the `inventory.cache_fast_path` flag was enabled during a high-contention sale.
4. Check lock wait metrics on the database for the `stock` table.

## Mitigation
- Disable the cached fast path with the `inventory.cache_fast_path` flag so all reservations take the row lock.
- Mark oversold SKUs as unavailable and let Customer Support contact affected customers.
- Enable a virtual waiting room for the flash-sale page to reduce contention.

## Escalation
- Notify the Merchandising team and Customer Support about oversold orders.
