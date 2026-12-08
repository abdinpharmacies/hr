da8630b4 | Hossam Elsheikh | 2026-12-08 | ab_purchase/FEAT: track purchase receipt actions in Pending Inventory chatter

Current changes before commit:

- Use the existing Pending Main inventory status for returned receipts and preserve access to their linked history.

- Preserve read access and the posting guard for receipts already stored as rejected.

Files changed:

- ab_purchase/__manifest__.py
- ab_purchase/changelog.d/2026-12-08-purchase-receipt-correction.md
- ab_purchase/models/ab_inventory_inherit.py
- ab_purchase/models/ab_purchase_header.py
