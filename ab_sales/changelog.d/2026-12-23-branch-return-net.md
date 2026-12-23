Commit: 936c0eb5
Author: Alhassan Hossny
Date: 2026-12-20
Original commit subject: ab_sales/fix: keep sales channel out of Branch sale options

- Kept Call Center sales channel choices separate from Branch sale options.

Files changed:
- ab_sales/models/ab_sales_branch_api_client.py
- ab_sales/models/bill_corrections.py
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/changelog.d/2026-12-20-local-sales-channel.md

Current changes before commit:
- Populate the Branch return draft's original sale net when loading return lines so a full return shows its expected refund value.
- Allow a pickup bill to submit after its offline customer details have been confirmed in Customer Lookup.

Files changed:
- ab_sales/models/ab_sales_branch_api_client.py
- ab_sales/static/src/pos/pos_action.js
- ab_sales/changelog.d/2026-12-23-branch-return-net.md
