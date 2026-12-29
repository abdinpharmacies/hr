f655d2e5 | emadco88 | 2026-12-28 | fix(ab_inventory_management): apply batch conversions and recover failed correction confirmations

- Branch correction requests apply the recorded batch terms and retry failed confirmations.

Files changed:
- `ab_inventory_management/models/submission.py`

Current changes before commit:

- Sync pending batch selling prices every hour using the existing Central connection. Manual Apply and the scheduled job use the same price application logic and retain the original acknowledgement for retries.
- Apply verified price corrections before checking a reused batch on a receipt, without changing purchase cost or stock quantities.

Files changed:
- `ab_inventory_management/__manifest__.py`
- `ab_inventory_management/changelog.d/2026-12-29-batch-prices.md`
- `ab_inventory_management/data/batch_price_sync.xml`
- `ab_inventory_management/i18n/ar.po`
- `ab_inventory_management/i18n/ar_001.po`
- `ab_inventory_management/models/__init__.py`
- `ab_inventory_management/models/batch_price_sync.py`
- `ab_inventory_management/models/submission.py`
