1bcf80dd | hager yasser | 2026-12-22 | ab_sales/FIX: correct Bill Wizard timezone display and date filtering

- Corrected Bill Wizard timezone display and date filtering.

Files changed:
- ab_sales/changelog.d/2026-12-22-bill-wizard-timezone.md
- ab_sales/models/ab_sales_ui_api_bill_wizard_inherit.py
- ab_sales/static/src/bill_wizard/bill_wizard_action.js

Current changes before commit:

- Resolve submitted POS receipts through the same stored invoice and receipt renderer used by Bill Wizard and Cashier, ignoring stale browser totals.
- Preserve unit names and insurance details in draft POS receipt payloads without changing invoice prices or accounting.

Files changed:
- ab_sales/models/ab_sales_ui_api_bill_wizard_inherit.py
- ab_sales/static/src/pos/pos_printer.js
- ab_sales/changelog.d/2026-12-24-shared-receipt-rendering.md

Validation:
- Passed 71 local rendering, direct-print capture, saved-invoice scope, draft metadata and side-effect checks across ordinary, promotion, zero-pay contract and partial-pay contract receipts in A4 and POS 80mm formats.
- Cashier already used the Bill Wizard renderer before this change; parity and payment-method details were verified without changing cashier code.
- Targeted upgrades passed on the isolated local codex_receipt_parity_20261224 database; Arabic catalogs passed format checks. No new user-facing source strings were added.
- No changes to local dev-migrate19 or any server. Physical printers were not used.
