# Cashier stock-state delivery

Commit `aaf7bb11` — emadco88 — 2026-12-08  
`ab_sales UPD use Branch-owned stock with ordered sync and receipt batch imports`

- Introduced ordered stock events for Branch-owned stock.

## Current changes before commit:

- Queue payment and refund events locally without checking the Central connection during settlement. Delivery still checks the destination and keeps the existing replay order.
- Stock movements still use the existing authority and synchronization checks.

Files changed:

- `__manifest__.py`
- `models/local_stock.py`
- `models/stock_ledger.py`
- `changelog.d/2026-12-08-cashier-stock-state.md`
