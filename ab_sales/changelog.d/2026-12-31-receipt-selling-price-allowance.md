# Selling-price allowance on batch receipts

Commit: `8a1bce18da8d8bf17e7e833d1e23ddca1adf672d`  
Author: emadco88  
Date: 2026-12-28  
Subject: `ab_product_source/ UPD now it has all uom vars`

- Preserved batch selling units and allowed up to 1 EGP of purchase-price difference when receiving a previously used batch.

Files changed: `models/receipt_batches.py`.

## Current changes before commit:

- Accept a selling-price difference of up to and including 1 EGP when receiving a batch already used in the Branch ledger. Keep the recorded batch prices.

Files changed:
- `models/receipt_batches.py`
- `changelog.d/2026-12-31-receipt-selling-price-allowance.md`
