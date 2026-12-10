2a1b411e | emadco88 | 2026-12-10 | Track Branch sales, stock, and cashier sync separately

Current changes before commit:

- Keep draft quantities, units, batches, and notes in the browser; keep historical PrePending records read-only.
- Submit directly to Pending for the cashier and use Check Return to recover a submission without reposting.
- Show the frozen refund amount on posted returns and keep the refund from crediting inventory again.

Files changed:

- ab_sales/__manifest__.py
- ab_sales/changelog.d/2026-12-10-browser-return-drafts.md
- ab_sales/changelog.d/2026-12-10-return-submit.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/models/ab_sales_return_header.py
- ab_sales/models/ab_sales_return_line.py
- ab_sales/models/ab_sales_return_ui_api.py
- ab_sales/models/stock_ledger.py
- ab_sales/static/src/sales_return/ab_sales_return_ui_api.js
- ab_sales/static/src/sales_return/ab_sales_return_ui_api.xml
- ab_sales/tests/test_item_type_filters.py
- ab_sales/tests/test_total_return_invoice.py
- ab_sales/views/ab_sales_return.xml
