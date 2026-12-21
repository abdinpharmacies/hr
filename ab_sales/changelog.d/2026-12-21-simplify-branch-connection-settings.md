Commit: 936c0eb5
Author: Alhassan Hossny
Date: 2026-12-20
Original commit subject: ab_sales/fix: keep sales channel out of Branch sale options

- Kept Sales Channel out of Branch sale choices and clarified option errors.

Files changed:
- ab_sales/models/ab_sales_branch_api_client.py
- ab_sales/models/bill_corrections.py
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/changelog.d/2026-12-20-local-sales-channel.md

Current changes before commit:
- Move Active directly below DB Serial on the Branch Connection form.
- Remove the Advanced Settings section while retaining its hidden fields, defaults, and validation in the model.

Files changed:
- ab_sales/views/ab_sales_branch_rpc_config_views.xml
- ab_sales/changelog.d/2026-12-21-simplify-branch-connection-settings.md
