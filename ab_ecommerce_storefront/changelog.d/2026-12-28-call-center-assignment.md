# Call center ownership and new-order notifications

## Current changes before commit:

- Add Call Center Manager as a separate storefront operation. Assigning it removes Follow Up Orders; switching back removes the manager role. Validate direct and inherited membership paths.
- Rotate customer checkout assignments between active follow-up employees in the order company. Public/portal carts remain unassigned until submission; managers and administrators are excluded from rotation.
- Restrict follow-up employees to their own order headers, lines and prescription requests through global record rules. Managers retain company-scoped visibility and assignment controls without receiving general Sales Manager privileges.
- Preserve prescription customer identity, carry its responsible employee into the quotation and synchronize responsibility when linked orders are reassigned.
- Show one live popup and create one saved follow-up activity for the responsible employee and each authorized manager. Checkout requires a submitted payment transaction; opening the payment page or retrying checkout does not duplicate notifications. Activity creation suppresses email notifications.
- Keep orders available to managers when no eligible employee exists. Managers can assign selected existing unassigned or ineligible-owner orders from the order list.
- Add 14 exported English/Arabic terms to both Arabic catalogs. Validate syntax and English/Arabic runtime role names and notification content.
- Pass 21 transaction tests and a separate two-request concurrency check with an automatic serialization retry. Final module upgrade loads the restricted assignment fields successfully.

Files changed:

- `ab_ecommerce_storefront/changelog.d/2026-12-28-call-center-assignment.md`
- `ab_ecommerce_storefront/changelog.d/current.md`
- `ab_ecommerce_storefront/controllers/checkout_submission.py`
- `ab_ecommerce_storefront/i18n/ab_ecommerce_storefront.pot`
- `ab_ecommerce_storefront/i18n/ar.po`
- `ab_ecommerce_storefront/i18n/ar_001.po`
- `ab_ecommerce_storefront/models/__init__.py`
- `ab_ecommerce_storefront/models/call_center_assignment.py`
- `ab_ecommerce_storefront/models/prescription_order.py`
- `ab_ecommerce_storefront/models/sale_order.py`
- `ab_ecommerce_storefront/models/staff_directory.py`
- `ab_ecommerce_storefront/models/staff_permissions.py`
- `ab_ecommerce_storefront/security/call_center_rules.xml`
- `ab_ecommerce_storefront/security/security_groups.xml`
- `ab_ecommerce_storefront/security/staff_operation_rules.xml`
- `ab_ecommerce_storefront/views/call_center_order_views.xml`
- `ab_ecommerce_storefront/views/prescription_order_views.xml`
- `ab_ecommerce_storefront/views/staff_operation_views.xml`
- `ab_ecommerce_storefront/wizard/staff_user.py`

Development evidence: `outputs/validation/call-center-assignment-20261228/RESULTS.md`.
Existing SEO, shortage-import and stock-display work is preserved separately.
No production deployment or existing-order bulk reassignment was performed.

## Recent relevant commit

Commit: `51ee4c91`
Author: Mohamed Fawzy
Date: 2026-12-24 (author date)
Original subject: `ab_ecommerce_storefront/IMP: restore cancelled orders to their previous status`

- Restore cancelled website orders to the saved prior state using normal order and stock workflows.

Files changed:

- `ab_ecommerce_storefront/changelog.d/2026-12-24-restore-cancelled-orders.md`
- `ab_ecommerce_storefront/changelog.d/current.md`
- `ab_ecommerce_storefront/i18n/ab_ecommerce_storefront.pot`
- `ab_ecommerce_storefront/i18n/ar.po`
- `ab_ecommerce_storefront/i18n/ar_001.po`
- `ab_ecommerce_storefront/models/sale_order.py`
- `ab_ecommerce_storefront/views/call_center_order_views.xml`
