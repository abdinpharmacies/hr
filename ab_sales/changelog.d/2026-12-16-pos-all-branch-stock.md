e6234975 | demo-erp19 | 2026-12-07 | ab_sales/ UPD to replace ab_central_sync logic

- Introduced the Central stock totals lookup scoped to the calling replica's sales stores.

Files changed:

- ab_sales/models/receiver.py

Current changes before commit:

- Add a read-only lookup for stock at all active sales stores in the calling store's company.
- Apply the Central ledger's expiry, unit conversion, and transfer hold calculations in the new lookup.

Files changed:

- ab_sales/changelog.d/2026-12-16-pos-all-branch-stock.md
- ab_sales/models/receiver.py
