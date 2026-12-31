f6e094f5 | emadco88 | 2026-12-31 | Revert "ab_sales_cashier/FIX: show shift handover employee and read-only journal line details"

- Restored the previous cashier journal view.

Files changed:

- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-29-cashier-journal-details.md
- ab_sales_cashier/i18n/ar.po
- ab_sales_cashier/i18n/ar_001.po
- ab_sales_cashier/models/journal.py
- ab_sales_cashier/views/journal.xml

Current changes before commit:

- Check the selected store for pending sales and returns before opening the closing window. Show up to 2,000 bills regardless of the search filter.
- Require acknowledgment to continue with pending bills. Going back clears the filter and refreshes the queue without saving any documents.
- Keep cashier shortcuts inactive during the check and show the confirmation in English or Arabic.

Files changed:

- ab_sales_cashier/changelog.d/2026-12-31-pending-close.md
- ab_sales_cashier/i18n/ar.po
- ab_sales_cashier/i18n/ar_001.po
- ab_sales_cashier/static/src/cashier/cashier_action.js
- ab_sales_cashier/static/src/cashier/cashier_action.xml
