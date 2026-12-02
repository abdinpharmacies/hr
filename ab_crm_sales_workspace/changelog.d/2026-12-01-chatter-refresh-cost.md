# 19.0.1.44.12 — Reduce conversation refresh work

Developer: Alhassan Hossny

Previous module commit: e0c05c78 | Alhassan Hossny | 2026-12-01 | ab_crm_sales_workspace/FIX: coalesce inbox refresh and render committed replies

Current changes before commit:

- Read stream unread counts directly instead of constructing full inbox previews during conversation detail and incremental refresh.
- Preserve existing message serialization, access checks, send behavior and five-second polling fallback.
- Keep English UI strings and both Arabic catalogs unchanged.

Files changed:
- `ab_crm_sales_workspace/__manifest__.py`
- `ab_crm_sales_workspace/models/workspace.py`
- `ab_crm_sales_workspace/changelog.d/2026-12-01-chatter-refresh-cost.md`

Validation:

Live local verification after the operator restarted Odoo (process 3982755): three detail requests returned HTTP 200 in 0.330–0.422 seconds; the first five incremental refreshes returned HTTP 200 in 0.364–0.498 seconds with 319 queries, versus 333 in the earlier observation. This is a small ordinary-use sample, not a controlled throughput measurement. No external messages were sent for validation.
