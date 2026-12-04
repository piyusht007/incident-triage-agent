---
id: cdn-stale-content
title: CDN serving stale or broken assets
service: cdn-edge
severity: SEV3
tags: cdn, edge, cache-purge, assets, frontend
---
# CDN serving stale or broken assets

## Symptoms
- After a frontend release, users see a blank checkout page or old JavaScript bundles.
- Browser console shows `ChunkLoadError: Loading chunk failed` or 404s for hashed assets.
- The CDN cache hit ratio is normal, but the origin serves new HTML that references assets missing at the edge.

## Diagnosis
1. Check the response header `x-cache` and the `age` value for `index.html`; HTML must not be cached for more than 60 seconds.
2. Verify that the deploy uploaded new hashed assets before switching HTML.
3. Check whether the old assets were deleted from the origin bucket too early.

## Mitigation
- Purge HTML paths with `cdnctl purge --path "/*.html"`; avoid a full-site purge because it overloads the origin.
- Restore deleted assets from the previous release artifact so that old HTML keeps working.
- Set `Cache-Control: no-cache` on HTML and `max-age=31536000, immutable` on hashed assets.

## Escalation
- Escalate to the Web Platform team if checkout-web is broken for more than 10 minutes.
