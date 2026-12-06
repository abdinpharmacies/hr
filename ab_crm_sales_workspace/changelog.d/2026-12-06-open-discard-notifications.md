# 19.0.1.44.23 — Open Chatter and discard displayed notifications

Developer: Alhassan Hossny

Previous relevant commit: b97e4702 | Alhassan Hossny | 2026-12-06 | ab_crm_sales_workspace/FIX: combine channel and order notifications

Current changes before commit:

- Always navigate to the Sales Chatter action when opening the summary notification.
- After successful navigation, acknowledge every captured alert target through the existing permission-checked API and dismiss the displayed notification.
- Keep conversation read positions separate from alert acknowledgements; preserve new arrivals outside the captured message IDs.
- Retain retryable notifications on navigation/acknowledgement failures and guard duplicate clicks, changed sessions and changed companies.
- Refresh notification state across tabs after acknowledgement; do not close a newer replacement popup while an older click finishes.
- Update documentation and module version. No translated strings changed.

Validation:

- Actual notification-service regression with mocked Odoo services passed: combined/paginated totals, action navigation despite an existing focus handler, per-target captured acknowledgements, removal, navigation/RPC failures, duplicate clicks, concurrent arrivals and logout during navigation.
- Local regression: `tests/test_notification_summary.cjs`, excluded from runtime delivery by the existing ignore rule.
- Targeted upgrade on isolated `crm_saved_replies_validation_20261206`; log `/tmp/crm-notification-open-upgrade.log`.
- No production changes or live service restarts; no browser visual validation or real provider messages.

Files changed:
- `ab_crm_sales_workspace/static/src/session_service.js`
- `ab_crm_sales_workspace/__manifest__.py`
- `ab_crm_sales_workspace/README.md`
- `ab_crm_sales_workspace/changelog.d/2026-12-06-open-discard-notifications.md`
- `ab_crm_sales_workspace/tests/test_notification_summary.cjs` (local development only)
