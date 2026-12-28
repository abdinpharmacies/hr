## b1750cdcd4be8eb34f7977b08db0c7fd8b22bb40 - erp19 - 2026-12-27

Original commit subject: ab_sales/models/receiver.py UPD allow Stock reader to see all stock

User-facing changes:
- Allow authorized stock readers to inspect store stock balances.

Files changed:
- ab_sales/STOCK_LEDGER.md
- ab_sales/changelog.d/2026-12-27-stock-reader-store-balances.md
- ab_sales/models/receiver.py

## Current changes before commit:

User-facing changes:
- Show the existing creator, creation time, last editor, and last update time in received invoice and return lists and forms.
- Add invoice and return Pivot views for reported settlement/refund amounts by store and transaction month, with invoice currency grouping.
- Add searches, status and date filters, and grouping by store, branch, status, audit users and dates; invoices also support customer, contract, and currency grouping.
- Translate the added labels into Arabic in both catalogs and increment the module version to 19.0.5.0.25.

Verification:
- Install the current Sales dependency chain in a fresh isolated database, then upgrade Sales and Inventory after the changes.
- Verify both actions, lists, forms, search menus and Pivot views as normal Administrator in English and Arabic.
- Execute every predefined filter and grouping, check fixture aggregates, and confirm received sales documents remain read-only.

Files changed:
- ab_sales/__manifest__.py
- ab_sales/changelog.d/2026-12-28-received-document-reporting.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/views/sales_receiver.xml
