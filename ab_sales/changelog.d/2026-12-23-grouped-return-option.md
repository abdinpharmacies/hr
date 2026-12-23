Commit: 29b2c0e8
Author: Alhassan Hossny
Date: 2026-12-13
Original commit subject: ab_sales/feat: route Call Center sales through connected Branch APIs

- Routed Call Center return selection through the connected Branch API.

Files changed:
- ab_sales/models/ab_sales_branch_api_client.py
- ab_sales/static/src/sales_return/ab_sales_return_ui_api.xml

Current changes before commit:
- Label the Branch automatic allocation choice clearly for grouped-stock returns.
- Translate the new choice in both Arabic language files.

Files changed:
- ab_sales/static/src/sales_return/ab_sales_return_ui_api.xml
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/changelog.d/2026-12-23-grouped-return-option.md
