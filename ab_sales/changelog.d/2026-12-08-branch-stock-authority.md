## Current changes before commit:

- Authorize one Branch stock writer per reconciled store and mirror strictly
  sequenced events without using stale Central availability to reject checkout.
- Keep Central ownership of release and receiving workflows.

Files changed:

- `ab_sales/__manifest__.py`
- `ab_sales/STOCK_LEDGER.md`
- `ab_sales/i18n/{ar.po,ar_001.po}`
- `ab_sales/models/{__init__.py,local_stock.py,receiver.py}`
- `ab_sales/changelog.d/2026-12-08-branch-stock-authority.md`
