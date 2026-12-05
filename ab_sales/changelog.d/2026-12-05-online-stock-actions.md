4664edbb9 | emadco88 | 2026-12-05 | ab_sales/ FIX lock

Current changes before commit:
- Offer online purchase receipt approval and shortage confirmation from the branch POS without the branch sync journal. Reuse employee receipt permissions, user shortage scope and Central's revision and request identifiers.

Files changed:
- ab_sales/models/__init__.py
- ab_sales/models/purchase_receipt.py
- ab_sales/static/src/pos/pos_action.js
- ab_sales/static/src/pos/pos_action.xml
- ab_sales/static/src/pos/purchase_receipt_dialog.js
- ab_sales/static/src/pos/purchase_receipt_dialog.xml
- ab_sales/static/src/pos/shortage_dialog.js
- ab_sales/static/src/pos/shortage_dialog.xml
- ab_sales/static/src/pos/online_receipts.scss
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/changelog.d/2026-12-05-online-stock-actions.md
