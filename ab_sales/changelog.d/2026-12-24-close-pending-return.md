Commit: 6e0ec2dd56d7f86c983dd09a64a94641abfe2528
Author: Alhassan Hossny
Date: 2026-12-23
Original commit subject: ab_sales/ui: clarify grouped returns for offline Call Center sales

- Clarified Sales Return popup labels and grouped offline return choices.

Files changed:
- ab_sales/changelog.d/2026-12-23-grouped-return-option.md
- ab_sales/changelog.d/2026-12-23-return-popup-layout.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/models/ab_sales_return_ui_api.py
- ab_sales/static/src/sales_return/ab_sales_return_ui_api.js
- ab_sales/static/src/sales_return/ab_sales_return_ui_api.xml

Current changes before commit:

- Close the Sales Return popup after the existing commit response confirms Pending and a positive Branch return ID.
- Keep the popup open for uncertain responses and show a translated warning if closing fails.
- Leave the Call Center and Branch return workflow unchanged.

Files changed:
- ab_sales/changelog.d/2026-12-24-close-pending-return.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/static/src/sales_return/ab_sales_return_ui_api.js
