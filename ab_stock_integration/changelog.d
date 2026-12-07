Current changes before commit:

- Remove company ownership from stores and posting locks. Restrict stock and bound source records to assigned stores, with the existing administrator and inventory manager roles.

Files changed:
- ab_stock_integration/README.md
- ab_stock_integration/__manifest__.py
- ab_stock_integration/changelog.d
- ab_stock_integration/models/inventory.py
- ab_stock_integration/models/res_users.py
- ab_stock_integration/models/store.py
- ab_stock_integration/security/record_rules.xml

Recent commit: aacb93ce1 | hossam elsheikh | 2026-12-01 | ab_stock_integration: Use recorded batch factors when posting stock

0687472d | emadco88 | 2026-11-11 | NEW INIT from dev-central19

- Added stock integration for native sales.

Files changed:

- ab_stock_integration/README.md
- ab_stock_integration/__init__.py
- ab_stock_integration/__manifest__.py
- ab_stock_integration/changelog.d
- ab_stock_integration/i18n/ar.po
- ab_stock_integration/i18n/ar_001.po
- ab_stock_integration/models/__init__.py
- ab_stock_integration/models/inventory.py
- ab_stock_integration/models/product.py
- ab_stock_integration/models/res_users.py
- ab_stock_integration/models/source.py
- ab_stock_integration/models/store.py
- ab_stock_integration/security/ir.model.access.csv
- ab_stock_integration/security/record_rules.xml
- ab_stock_integration/views/integration.xml

c9ab0b76 | Hossam Elsheikh | 2026-12-01 | ab_stock_integration: Check ledger and unit compatibility for native stock

- Maintained the stock integration.

Files changed:

- ab_stock_integration/models/inventory.py

Previous recorded changes:

- Keep native inventory availability tied to ledger support. Read the recorded factor when getting the posting basis for a batch.

Files changed:

- ab_stock_integration/models/inventory.py
- ab_stock_integration/models/source.py

Current changes before commit:

- Remove inventory integration rules that depended on the removed Central
  user store assignment. Keep the existing model permissions and stock
  posting locks.

Files changed:

- ab_stock_integration/__manifest__.py
- ab_stock_integration/models/__init__.py
- ab_stock_integration/models/res_users.py (removed)
- ab_stock_integration/security/record_rules.xml (removed)
- ab_stock_integration/changelog.d
