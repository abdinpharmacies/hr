# Customer service order column

## Current changes before commit:

- Display Customer Service instead of the native Salesperson label for the assigned employee column in the storefront order table; show خدمة العملاء in Arabic.
- Preserve the existing `user_id` field, assignments, permissions and native sales screens outside the storefront order table.
- Export the label from Odoo 19 and reuse the existing English/Arabic catalog entry with the order-table view reference.

Files changed:

- `ab_ecommerce_storefront/changelog.d/2026-12-28-customer-service-column.md`
- `ab_ecommerce_storefront/views/call_center_order_views.xml`
- `ab_ecommerce_storefront/i18n/ab_ecommerce_storefront.pot`
- `ab_ecommerce_storefront/i18n/ar.po`
- `ab_ecommerce_storefront/i18n/ar_001.po`

## Recent relevant commit

Commit: `ea7b942b`
Author: Mohamed Fawzy
Date: 2026-12-28
Original subject: `ab_ecommerce_storefront/IMP: rename customer service and order follow-up manager role`

- Rename the manager role and related validation messages in English and Arabic.

Files changed:

- `ab_ecommerce_storefront/changelog.d/current.md`
- `ab_ecommerce_storefront/i18n/ab_ecommerce_storefront.pot`
- `ab_ecommerce_storefront/i18n/ar.po`
- `ab_ecommerce_storefront/i18n/ar_001.po`
- `ab_ecommerce_storefront/models/call_center_assignment.py`
- `ab_ecommerce_storefront/models/staff_directory.py`
- `ab_ecommerce_storefront/security/security_groups.xml`
