Current changes before commit:
Commit: Uncommitted; no commit metadata exists yet.
- Add the Branch stocktaking variant with module-owned count documents,
  exact signed batch allocations and recovery links.
- Add the copied, module-scoped Transfer-style counting workspace, drafts,
  ready projections, immediate/atomic bulk posting and durable queued delivery.
- Protect stocktaking history and movements; add English/Arabic UI catalogs.
- Retain implementation approvals and local validation evidence separately.
Files changed:
- README.md
- VALIDATION.md
- __init__.py
- __manifest__.py
- allocation.py
- changelog.d
- data/queue_job.xml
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
- static/src/stocktaking_window.js
- static/src/stocktaking_window.scss
- static/src/stocktaking_window.xml
- views/stocktaking.xml
