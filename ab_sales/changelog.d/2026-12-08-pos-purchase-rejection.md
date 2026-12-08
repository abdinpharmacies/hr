aaf7bb11 | emadco88 | 2026-12-08 | ab_sales UPD use Branch-owned stock with ordered sync and receipt batch imports

- Branch-owned stock supports ordered synchronization and receipt batch imports.

Current changes before commit:

- Send a rejection directly to Central without posting stock. Block rejection if the branch already approved the receipt.
- Carry the employee name through queued purchase approval.

Files changed:

- ab_sales/__manifest__.py
- ab_sales/changelog.d/2026-12-08-pos-purchase-rejection.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/models/stock_ledger.py
