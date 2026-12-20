Commit: 8230d311
Author: Alhassan Hossny
Date: 2026-12-15
Original commit subject: ab_sales/fix: allow scoped stores and refresh Branch returns

- Allowed scoped stores and refreshed Branch return handling.

Files changed:
- ab_sales/models/ab_sales_branch_api_client.py

Current changes before commit:
- Keep Sales Channel out of the Branch sale option lookup and choices.
- Name the failing contract, doctor, or promotion in Branch option errors, including bill corrections.
- Add Arabic translations for the new option errors and names.

Files changed:
- ab_sales/models/ab_sales_branch_api_client.py
- ab_sales/models/bill_corrections.py
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/changelog.d/2026-12-20-local-sales-channel.md
