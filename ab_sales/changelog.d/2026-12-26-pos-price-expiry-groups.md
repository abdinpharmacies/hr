## 62208e4eee55b8296c57d4486547a5886ba47bdf - emadco88 - 2026-10-27

Original commit subject: ab_sales/ FIX price tags

- Build and refresh Call Center POS price badges from Branch stock.

Files changed:
- `models/ab_sales_pos_api.py`
- `models/branch_services.py`

## Current changes before commit:

- Show a separate POS price badge for each stock price and expiry date, with its own quantity. Stock with no expiry date is shown separately without a date.
- Preserve existing selling-price selection and the default-price fallback; no changes to stock allocation or sale submission.

Files changed:
- `models/ab_sales_pos_api.py`
- `static/src/pos/pos_action.xml`
- `changelog.d/2026-12-26-pos-price-expiry-groups.md`
