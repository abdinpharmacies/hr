# Callcenter branch selection and return repair

Recent module commit: 6ca63273d693316e6014012c6d835f2cb8d9fe8f | Alhassan Hossny | 2026-12-14 | ab_sales: match production replica store fallback

- Kept replica store fallback for sales when its allowed list is empty.

Files changed:

- `ab_sales/changelog.d/2026-12-14-production-replica-scope.md`
- `ab_sales/models/ab_sales_branch_api_client.py`
- `ab_sales/models/ab_sales_header.py`
- `ab_sales/models/ab_sales_pos_api.py`
- `ab_sales/models/ab_sales_return_header.py`
- `ab_sales/models/branch_services.py`

Current changes before commit:

- Allow every replica and employee scoped sales store in drafts and selectors even when its Branch connection is unverified or unavailable; deny stores when no replica exists.
- Refresh pending Branch returns on Bill Wizard load, explicit refresh, dialog close, and the scheduled sweep.
- Translate the new return refresh message in both Arabic catalogs.

Files changed:

- `ab_sales/i18n/ar.po`
- `ab_sales/i18n/ar_001.po`
- `ab_sales/models/ab_sales_branch_api_client.py`
- `ab_sales/models/ab_sales_header.py`
- `ab_sales/models/ab_sales_pos_api.py`
- `ab_sales/models/ab_sales_return_header.py`
- `ab_sales/models/branch_bills.py`
- `ab_sales/models/branch_services.py`
- `ab_sales/static/src/bill_wizard/bill_wizard_action.js`
