# Follow-up order visibility

## Current changes before commit:

- Allow Follow Up Orders staff to read all website orders, order lines and prescription requests within their existing company scope, including unassigned orders and orders assigned to colleagues.
- Filter Assigned Orders and its dashboard count to the current follow-up employee. Preserve the manager and administrator view of all assigned orders and the existing operational status filters.
- Preserve assigned-record restrictions for changes and manager/administrator-only reassignment through direct ORM calls.
- Keep existing English and Arabic UI strings unchanged.

Files changed:

- `ab_ecommerce_storefront/security/call_center_rules.xml`
- `ab_ecommerce_storefront/models/order_overview.py`
- `ab_ecommerce_storefront/changelog.d/current.md`
- `ab_ecommerce_storefront/changelog.d/2026-12-29-order-visibility.md`

Development validation: `outputs/validation/order-visibility-20261229/README.md`.

## Recent relevant commit

Commit: `b1e2e43c`
Author: Mohamed Fawzy
Date: 2026-12-28
Original subject: `ab_ecommerce_storefront/IMP: assign customer orders to follow-up employees and notify managers`

- Assign customer orders to follow-up employees and notify managers.
- Restrict follow-up employees to assigned orders, lines and prescription requests.

Files changed relevant to this correction:

- `ab_ecommerce_storefront/security/call_center_rules.xml`
