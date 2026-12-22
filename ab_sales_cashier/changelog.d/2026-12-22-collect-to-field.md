f32790e94c1cdeb9ce957aa6c7fd24dfd4b37875 | erp19 | 2026-12-22 | ab_sales_cashier/ FIX posting lines

- Post valid mirrored payment and refund lines once and link the verified source document when available.

Files changed:
- `README.md`
- `__manifest__.py`
- `changelog.d/2026-12-21-cashier-independent-posting.md`
- `changelog.d/2026-12-21-cashier-receipt-posting.md`
- `changelog.d/2026-12-21-running-total-handover.md`
- `migrations/19.0.5.2.0/pre-migrate.py`
- `models/journal.py`
- `models/journal_mirror.py`

Current changes before commit:

- Add the `collect_to_ids` field to Cashier Accounts to store transfer destinations.

Files changed:
- `models/journal.py`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `changelog.d/2026-12-22-collect-to-field.md`

Validation:
- Installed and upgraded the Central module on an isolated Odoo 19 database. Verified empty, multiple, and removed destinations, one-way links, account access, and English and Arabic field labels.
