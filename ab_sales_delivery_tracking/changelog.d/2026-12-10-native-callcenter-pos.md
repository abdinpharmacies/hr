# Queue delivery notices for native Branch invoices

Previous module commit: 5d2f6bc8 | emadco88 | 2026-10-22 | ab_sales_delivery_tracking/ UPD add the allowd fields via hook

Current changes before commit:

- Preserve the installed delivery notification option for posted Branch sales.
- Use the Branch invoice number in delivery records for native sales.

Files changed:

- `ab_sales_delivery_tracking/changelog.d/2026-12-10-native-callcenter-pos.md`
- `ab_sales_delivery_tracking/models/ab_delivery_request.py`
- `ab_sales_delivery_tracking/models/ab_sales_header.py`
