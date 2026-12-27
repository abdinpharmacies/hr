## 5c34498aecc78ef0576772911033d554b899c915 - Alhassan Hossny - 2026-12-26

Original commit subject: ab_sales/ FIX stock group

- Display stock quantities by price and expiry in the Call Center POS.

Files changed:
- `models/ab_sales_pos_api.py`
- `static/src/pos/pos_action.xml`
- `changelog.d/2026-12-26-pos-price-expiry-groups.md`

## Current changes before commit:

- Send selected price/expiry groups to capable Branches, preserving the existing request on retry.
- Duplicate an editable line or distribute an item's quantity across its groups with F8 or the row button.
- Keep the current bill available when invoking the POS row buttons or price badges.
- Review ambiguous or insufficient stock before submission and keep any actual shortage separate with its existing reason.

Files changed:
- `models/ab_sales_branch_api_client.py`
- `models/ab_sales_pos_api.py`
- `models/bill_corrections.py`
- `models/branch_services.py`
- `models/local_bills.py`
- `static/src/pos/pos_action.js`
- `static/src/pos/pos_action.xml`
- `static/src/pos/stock_distribution.js`
- `static/src/pos/stock_distribution.xml`
- `static/src/pos/zz_pos_unavailable_reason_patch.js`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `changelog.d/2026-12-26-callcenter-stock-distribution.md`
