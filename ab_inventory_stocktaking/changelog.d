Current changes before commit:
Commit: Uncommitted; no commit metadata exists yet.
- Add the Central stocktaking variant with module-owned count documents,
  exact signed batch allocations and recovery links.
- Validate enrolled Branch deliveries, mirror original movements idempotently,
  and keep assigned-store reconciliation separate from inventory posting.
- Protect stocktaking history and movements; add English/Arabic UI catalogs.
- Retain implementation approvals and local validation evidence separately.
Files changed:
- README.md
- VALIDATION.md
- __init__.py
- __manifest__.py
- allocation.py
- changelog.d
- i18n/ar.po
- i18n/ar_001.po
- models/__init__.py
- models/inventory.py
- models/stocktaking.py
- restricted_changes.d
- security/ir.model.access.csv
- security/record_rules.xml
- security/security_groups.xml
- static/description/icon.png
- views/stocktaking.xml
