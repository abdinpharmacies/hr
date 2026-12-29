# Follow-up cancellation of visible website orders

## Current changes before commit:

- Allow Follow Up Orders staff to cancel readable website orders in their allowed companies, including unassigned orders and orders assigned to colleagues.
- Validate the orders operation, model write ACLs, readable order headers and lines, website, company and warehouse before the existing scoped elevation for native cancellation.
- Preserve general assignment-based write restrictions, manager/administrator-only reassignment, confirmation/restore restrictions and the native locked-order guard.
- Retain native stock cancellation and reservation release. No live customer order is cancelled during validation or deployment.
- Keep all existing English and Arabic source strings unchanged.

Files changed:

- `ab_ecommerce_storefront/models/staff_permissions.py`
- `ab_ecommerce_storefront/changelog.d/current.md`
- `ab_ecommerce_storefront/changelog.d/2026-12-29-order-cancellation.md`

Validation: eight focused TransactionCase methods passed with zero failures/errors on isolated `codex_call_center_20261228`; see `outputs/validation/order-cancel-20261229/README.md`.

## Recent relevant commit

Commit: `edbaf740`
Author: Mohamed Fawzy
Date: 2026-12-29
Original subject: `ab_ecommerce_storefront/FIX: show all orders to follow-up staff`

- Make all company-authorized website orders readable by follow-up staff while preserving assignment-based write rules.
- Filter employee Assigned Orders to their own operational orders.

Files changed:

- `ab_ecommerce_storefront/changelog.d/2026-12-29-order-visibility.md`
- `ab_ecommerce_storefront/changelog.d/current.md`
- `ab_ecommerce_storefront/models/order_overview.py`
- `ab_ecommerce_storefront/security/call_center_rules.xml`
