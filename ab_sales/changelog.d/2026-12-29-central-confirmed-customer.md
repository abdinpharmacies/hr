## 30993f2474a5341a47f66eec46d602e57448dce0 - Alhassan Hossny - 2026-12-29

Original commit subject: ab_sales/Fix: include customer code in Branch sale references

- Send the selected customer's exact ID and code in Branch sale requests.

Files changed:
- `models/ab_sales_branch_api_client.py`
- `changelog.d/2026-12-29-customer-reference-code.md`

## Current changes before commit:

- Select a Central-confirmed customer while Branch replication is pending after checking the exact ID, code, active state, and requested phone and importing the local Callcenter copy.
- Let Check for customer complete the local import after a delayed confirmation; keep invalid, conflicting, queued, and unavailable results pending.
- Clarify the POS confirmation and workflow text, with matching Arabic translations.

Files changed:
- `models/branch_services.py`
- `static/src/pos/pos_action.js`
- `BRANCH_API_WORKFLOW.md`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `changelog.d/2026-12-29-central-confirmed-customer.md`
