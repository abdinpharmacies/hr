984f0327 | demo-erp19 | 2026-12-08 | ab_sales UPD mirror Branch stock events and update purchase receipt permissions

- Central can mirror branch stock and process purchase receipt batches.

Current changes before commit:

- Accept branch-scoped purchase rejection with a reason. Record receipt decisions on the inventory header with the employee and store.
- Serialize receipt decisions and replay completed requests without repeating stock or chatter entries.

Files changed:

- ab_sales/__manifest__.py
- ab_sales/changelog.d/2026-12-08-pos-purchase-rejection.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/models/receiver.py
