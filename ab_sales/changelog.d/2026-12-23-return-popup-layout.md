Commit: 29b2c0e8
Author: Alhassan Hossny
Date: 2026-12-13
Original commit subject: ab_sales/feat: route Call Center sales through connected Branch APIs

- Routed Call Center sales and returns through connected Branch APIs.

Files changed (relevant view):
- ab_sales/static/src/sales_return/ab_sales_return_ui_api.xml

Current changes before commit:
- Open Sales Return in an extra-large dialog and give Return Lines three quarters of the desktop row, leaving Summary, Notes, and Actions beside it.
- Reduce the return line field minimum widths and confine any remaining table overflow to horizontal scrolling within the Return Lines card.
- Open the Sales Return dialog expanded by default while preserving the dialog size button's ability to shrink and expand it.

Files changed:
- ab_sales/models/ab_sales_return_ui_api.py
- ab_sales/static/src/sales_return/ab_sales_return_ui_api.js
- ab_sales/static/src/sales_return/ab_sales_return_ui_api.xml
- ab_sales/changelog.d/2026-12-23-return-popup-layout.md
