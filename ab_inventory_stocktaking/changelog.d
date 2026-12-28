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
- Preserve the approved all-store/all-company stocktaking review scope.
- Add the technical JSON-2 gateway and encrypted per-Branch destinations,
  with exact source/target identities, unique store ownership and fixed actions.
- Preserve request identities and distinguish authoritative rejections from
  uncertain HTTP outcomes; never post stock in the gateway.
- Add Arabic translations, configuration guidance and 30 gateway checks.
Files changed:
- README.md
- VALIDATION.md
- __manifest__.py
- changelog.d
- i18n/ar.po
- i18n/ar_001.po
- models/__init__.py
- models/remote_gateway.py
- models/stocktaking.py
- remote_protocol.py
- remote_transport.py
- restricted_changes.d
- security/record_rules.xml
- security/security_groups.xml
