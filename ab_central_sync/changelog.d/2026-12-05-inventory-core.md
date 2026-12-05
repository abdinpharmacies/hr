69da39618 | emadco88 | 2026-12-05 | ab_central_sync/ UPD Make native Inventory Writers inherit the shared inventory role
- Inventory Writer inherits the shared inventory role.

Files changed:
- security/security_groups.xml
- changelog.d/2026-12-05-passive-erp.md

Current changes before commit:
- Install with Inventory only. Pair a replica and read inventory within its authorized store and company scope.
- The v3 connection probe reports protocol 0 without the native transaction receiver. Default policies cover Inventory and Product.
- Keep the shared Inventory Writer role; expose synchronization settings under Inventory.
- Serve current stock in selling units with batch details only for authorized stores; optionally share same-company store totals.
- Accept offline sale, payment, cancellation, return and refund reports with duplicate detection. A report never posts a stock or cash movement.

Files changed:
- API_SETUP.md
- README.md
- __init__.py
- __manifest__.py
- changelog.d/2026-12-05-inventory-core.md
- controllers/__init__.py
- controllers/gateway.py
- controllers/main.py
- data/gateway_policies.xml
- i18n/ar.po
- i18n/ar_001.po
- models/__init__.py
- models/access.py
- models/branch_sales.py
- models/cache.py
- models/enrollment.py
- models/gateway.py
- models/gateway_customer.py
- models/gateway_guard.py
- models/gateway_inventory.py
- models/gateway_policy.py
- models/inventory_units.py
- models/operation.py
- models/product.py
- models/replication.py
- models/rollout.py
- models/sales.py
- models/shortage.py
- models/store_ledger.py
- security/ir.model.access.csv
- security/record_rules.xml
- security/security_groups.xml
- static/src/central_sales_actions.js
- views/enrollment.xml
- views/gateway.xml
- views/operations.xml
- views/reconciliation.xml
- views/rollout.xml
- wizard/__init__.py
- wizard/sale_reconciliation.py
- workflow.md
