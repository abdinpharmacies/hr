# Mark as Delivered across follow-up assignments

## Current changes before commit:

- Allow follow-up staff and customer-service managers to mark readable website orders delivered in their permitted company scope, including unassigned orders and orders assigned to colleagues.
- Check model write ACLs, header/line read rules and website/company/warehouse scope before elevating only the fixed last-mile status, delivery timestamp and actor write.
- Preserve confirmed-sale, existing delivery, completed warehouse delivery and no-return requirements; validate the complete batch before any status update.
- Preserve general edits and manager-only reassignment restrictions and the existing Sales Administrator and legacy Call Center access paths.
- Keep existing English and Arabic source strings unchanged.

Files changed:

- `ab_ecommerce_storefront/models/sale_order.py`
- `ab_ecommerce_storefront/changelog.d/current.md`
- `ab_ecommerce_storefront/changelog.d/2026-12-30-mark-delivered-assignment.md`

Validation: 23 focused TransactionCase methods passed with zero failures/errors on isolated `codex_call_center_20261228`; see `outputs/validation/mark-delivered-assignment-20261230/README.md`.

## Recent relevant commit

Commit: `ff50f924`
Author: Mohamed Fawzy
Date: 2026-12-29
Original subject: `ab_ecommerce_storefront/FIX: allow staff to restore orders and reset quotations`

- Allow scoped restoration and quotation reset for readable orders while preserving general edits and reassignment restrictions.

Files changed:

- `ab_ecommerce_storefront/models/sale_order.py`
- `ab_ecommerce_storefront/models/staff_permissions.py`
- `ab_ecommerce_storefront/changelog.d/current.md`
- `ab_ecommerce_storefront/changelog.d/2026-12-29-order-recovery.md`
