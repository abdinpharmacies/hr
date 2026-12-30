Commit: d1ea828c43129045260a94d6a3a5de9996127041
Author: Mohamed Fawzy
Date: 2026-12-28
Subject: ab_inventory_stocktaking/ADD: add central stocktaking receiver and branch gateway
- Receive Branch count documents and forward scoped cross-Branch requests.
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
- models/remote_gateway.py
- models/stocktaking.py
- remote_protocol.py
- remote_transport.py
- restricted_changes.d
- security/ir.model.access.csv
- security/record_rules.xml
- security/security_groups.xml
- static/description/icon.png
- views/stocktaking.xml

Commit: 3a3a94cc351c57ca835101be8f72b3278c03456c
Author: Mohamed Fawzy <mohamed.fawzy.dev87@gmail.com>
Date: 2026-12-26 15:23:22 +0200
Subject: ab_inventory_stocktaking/ADD: add branch adjustment mirroring and stocktaking reconciliation
- Add Central validation and idempotent mirroring of Branch stocktaking adjustments.
- Keep assigned-store reconciliation separate from inventory posting.
- Include protected history, English/Arabic catalogs and local validation evidence.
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

Current changes before commit:
- Validate and forward the new read-only browser snapshot and explicit local
  draft upload/post requests through the existing scoped gateway.
- Bound sessions/documents/lines, exact payload keys, identities, revisions,
  duplicate groups, quantities and locally prepared states without new roles,
  fields, dependencies or transport endpoints.
- Record protocol parity and validation limits; this is source compatibility,
  not deployment or a live multi-instance test.
Files changed:
- VALIDATION.md
- changelog.d
- remote_protocol.py
