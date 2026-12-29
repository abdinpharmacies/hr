# Follow-up order restoration and quotation reset

## Current changes before commit:

- Allow follow-up staff to restore cancelled website orders and set eligible orders to quotation within their permitted company scope, including unassigned orders and orders assigned to colleagues.
- Check role, model write ACLs, readable headers/lines and website/company/warehouse consistency before scoped elevation for native workflow operations.
- Restore the recorded previous draft, sent or confirmed status atomically; retain history/state validation and native stock procurement/reservation behavior.
- Preserve native quotation-reset signature clearing and confirmed-order behavior, general write restrictions and manager/administrator-only reassignment.
- Keep existing English and Arabic source strings unchanged.

Files changed:

- `ab_ecommerce_storefront/models/sale_order.py`
- `ab_ecommerce_storefront/models/staff_permissions.py`
- `ab_ecommerce_storefront/changelog.d/current.md`
- `ab_ecommerce_storefront/changelog.d/2026-12-29-order-recovery.md`

Validation: fifteen focused TransactionCase methods passed with zero failures/errors on isolated `codex_call_center_20261228`; see `outputs/validation/order-recovery-20261229/README.md`.

## Recent relevant commit

Commit: `c885c98b`
Author: Mohamed Fawzy
Date: 2026-12-29
Original subject: `ab_ecommerce_storefront/FIX: allow staff to cancel visible website orders`

- Allow scoped cancellation of readable company-authorized website orders without changing general write or reassignment permissions.

Files changed:

- `ab_ecommerce_storefront/models/staff_permissions.py`
- `ab_ecommerce_storefront/changelog.d/current.md`
- `ab_ecommerce_storefront/changelog.d/2026-12-29-order-cancellation.md`
