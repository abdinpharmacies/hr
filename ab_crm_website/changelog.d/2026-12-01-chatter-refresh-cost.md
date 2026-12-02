# 19.0.1.18.10 — Reuse website inbox activity and unread metadata

Developer: Alhassan Hossny

Previous module commit: 1504940c | Alhassan Hossny | 2026-12-01 | ab_crm_website/FIX: reduce chat contention and batch inbox reads

Current changes before commit:

- Reuse the inbox candidate's activity cursor for order rows instead of recalculating the same activity during serialization.
- Cache target display/unread data within one request, retaining the existing user/company/context cache boundaries.
- Obtain stream unread totals without constructing unused inbox preview rows during detail refresh.
- Preserve target validation, legacy order-event matching, closed-chat behavior and existing translations.

Files changed:
- `ab_crm_website/__manifest__.py`
- `ab_crm_website/models/targets.py`
- `ab_crm_website/changelog.d/2026-12-01-chatter-refresh-cost.md`

Validation:

Live local verification after the operator restarted Odoo (process 3982755): three full inbox requests returned HTTP 200 in 1.049–1.421 seconds with 756 queries on the first request and 748 thereafter, versus approximately 812 in the earlier observation. Query reduction is modest and further inbox optimization remains useful. No QA or load-test files were created.
