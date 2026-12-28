Commit: 35f734752b824761c73c4fc85593d6df63a08b2b
Author: Mohamed Fawzy
Date: 2026-12-26
Subject: ab_inventory_stocktaking/ADD: add branch counting workspace and queued stock adjustments
- Add Branch counting sessions, stock adjustments, queued Central delivery,
  workflow access controls and English/Arabic screens.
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

Current changes before commit:
- Add a POS-style Close control, save edited drafts before closing, keep failed
  saves visible and retain pending remote recovery; release shortcuts when closed.
- Restyle the counting workspace to match the POS: dark tool header, compact
  numbered document rail, white panels, teal actions and a split search/table.
- Show counted/remaining group progress, preserve blank versus explicit zero,
  improve empty/loading feedback and display keyboard shortcuts individually.
- Add responsive stacking, contained table scrolling, accessible controls and
  Arabic number/date direction; translate 14 new screen terms in both catalogs.
- Make store search the primary selector with a filtered, scrollable list below.
- Keep the selector collapsed until clicked, show the selected store while
  closed, and close on selection, outside click, Escape or focus leaving it.
- Remember up to five recent authorized stores per browser/database/user and
  restore the most recent selection; tolerate corrupt or unavailable storage.
- Support Arabic search normalization, keyboard-accessible choices and RTL;
  add the four new labels to both Arabic catalogs.
- Preserve the prior decimal aggregation correction and precision evidence.
- Replace Committee/posting choices with Stocktaking Officer and Arabic labels.
- Open all store/company access and route remote counting/saving through Central
  to the owning Branch from the existing screen; keep native local workflows.
- Add durable request/result audit, bounded queue delivery, revision checks,
  idempotent target execution and server/browser result recovery.
- Keep credentials out of the UI/repository and protect technical operations.
- Record remote, native/access, JavaScript and bilingual validation evidence.
Files changed:
- README.md
- VALIDATION.md
- __manifest__.py
- changelog.d
- data/queue_job.xml
- i18n/ar.po
- i18n/ar_001.po
- models/__init__.py
- models/remote_operation.py
- models/stocktaking.py
- remote_protocol.py
- remote_transport.py
- restricted_changes.d
- security/ir.model.access.csv
- security/record_rules.xml
- security/security_groups.xml
- static/src/stocktaking_window.js
- static/src/stocktaking_window.scss
- static/src/stocktaking_window.xml
- views/stocktaking.xml
