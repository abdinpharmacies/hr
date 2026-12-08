# Local Cashier Save and Close

Commit `8ba317a7` — emadco88 — 2026-12-08  
`ab_sales_cashier UPD settle locally posted sales and returns`

- Enabled Cashier settlement for locally posted native bills and returns.

## Current changes before commit:

- Save payments and refunds locally; accounts with no journal entries start at zero.
- Close shifts locally, preserve submitted counts and transfers, and leave discrepancies for review instead of posting unverified adjustments.
- Retry the original report from Close Cashier. Delivery errors are shown without reopening the shift. The Central destination is validated only for delivery; an authenticated UUID-to-HDD transition may preserve the existing drawer.
- Added Arabic status text for both supported language codes.

Files changed:

- `__manifest__.py`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `models/handover.py`
- `models/journal.py`
- `models/journal_workflow.py`
- `models/split_payment.py`
- `static/src/cashier/cashier_action.js`
- `static/src/cashier/drawer_dialog.js`
- `static/src/cashier/drawer_dialog.xml`
- `views/journal.xml`
- `changelog.d/2026-12-08-local-close.md`
