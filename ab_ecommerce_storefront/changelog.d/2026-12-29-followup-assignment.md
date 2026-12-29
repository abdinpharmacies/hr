# Customer service assignment

## Current changes before commit:

- Distribute new website orders and prescription requests among online follow-up employees in the website company. Exclude stale connections, away/busy users, disabled accounts, managers, administrators and unrelated roles.
- Preserve an eligible employee selected by the manager, including manual assignment to an offline follow-up employee.
- Hide the inherited Salesperson selector in the storefront order form and show Customer Service instead. Restrict order and prescription selectors to active follow-up employees in the order company; retain server-side recipient and reassignment checks.
- Merge Odoo-exported Customer Service view references into both Arabic catalogs and the existing template without changing unrelated translations.

Files changed for this task:

- `ab_ecommerce_storefront/changelog.d/2026-12-29-followup-assignment.md`
- `ab_ecommerce_storefront/changelog.d/current.md`
- `ab_ecommerce_storefront/models/call_center_assignment.py`
- `ab_ecommerce_storefront/views/call_center_order_views.xml`
- `ab_ecommerce_storefront/views/prescription_order_views.xml`
- `ab_ecommerce_storefront/i18n/ab_ecommerce_storefront.pot`
- `ab_ecommerce_storefront/i18n/ar.po`
- `ab_ecommerce_storefront/i18n/ar_001.po`

Development validation: `outputs/validation/followup-assignment-20261229/README.md`.

## Recent relevant commit

Commit: `d6d1f1ef`
Author: Mohamed Fawzy
Date: 2026-12-28
Original subject: `ab_ecommerce_storefront/IMP: label order assignees as customer service`

- Label the assigned employee column Customer Service in the storefront order list, with Arabic translation.

Files changed:

- `ab_ecommerce_storefront/changelog.d/2026-12-28-customer-service-column.md`
- `ab_ecommerce_storefront/views/call_center_order_views.xml`
- `ab_ecommerce_storefront/i18n/ab_ecommerce_storefront.pot`
- `ab_ecommerce_storefront/i18n/ar.po`
- `ab_ecommerce_storefront/i18n/ar_001.po`
