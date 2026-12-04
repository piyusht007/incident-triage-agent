---
id: email-delivery-bounces
title: Transactional email bounces and delivery delays
service: notification-service
severity: SEV3
tags: email, smtp, bounces, notifications, deliverability
---
# Transactional email bounces and delivery delays

## Symptoms
- Hard bounce rate exceeds 5% on the "Notifications / Email" dashboard.
- notification-service logs show `550 5.7.1 message rejected` or `421 4.7.0 try again later`.
- Customers report missing password reset or order confirmation emails.

## Diagnosis
1. Check whether bounces come from one mailbox provider; a provider-specific spike usually means reputation throttling.
2. Verify SPF, DKIM and DMARC records for `mail.lumora.example` with `dig TXT`.
3. Check whether the email provider suspended the account because of a complaint rate above 0.3%.
4. Check the outbound queue depth in notification-service.

## Mitigation
- Fail over to the secondary email provider with the `notifications.email_provider=secondary` setting.
- Pause marketing campaigns to protect sender reputation for transactional mail.
- Retry soft bounces (4xx) with backoff; never retry hard bounces (5xx).

## Escalation
- Escalate to the Growth team if a marketing campaign caused the complaint spike.
