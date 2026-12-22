f32790e94 | erp19 | 2026-12-22 | ab_sales_cashier/ FIX posting lines

- Post received cashier lines separately from verification of the source sale or return.

Files changed (settlement receiver):

- ab_sales_cashier/models/journal_mirror.py

Current changes before commit:

- Compare Branch payment and refund totals to source documents at the store's currency precision, without changing the original amounts. Genuine mismatches still leave the document unsettled.

Files changed:

- ab_sales_cashier/changelog.d/2026-12-22-settlement-rounding.md
- ab_sales_cashier/models/journal_mirror.py
