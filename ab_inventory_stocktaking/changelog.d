Commit: fa016e153eb31d6f7fbed78e397f908a32043bd1
Author: Mohamed Fawzy
Date: 2026-12-31
Subject: ab_inventory_stocktaking/PERF: scope upload and posting to submitted stock groups
- Limit upload/post verification and durable responses to the submitted stock
  groups while preserving native validation and replay safety.
Files changed:
- README.md
- VALIDATION.md
- changelog.d
- models/browser_drafts.py
- models/stocktaking.py
- static/src/draft_workspace.js

Commit: f95786d96df62fea86a141d280d77488cee2878a
Author: Mohamed Fawzy
Date: 2026-12-30
Subject: ab_inventory_stocktaking/IMP: confirm document creation in the selected draft slot
- Confirm empty-slot document creation with a read-only store, explicit Create
  and restore navigation while retaining the session and slot.
Files changed:
- VALIDATION.md
- changelog.d
- i18n/ar.po
- i18n/ar_001.po
- static/src/stocktaking_window.js
- static/src/stocktaking_window.xml

Commit: bf81b5d2a1d149f572df01ed83687d91e6517682
Author: Mohamed Fawzy
Date: 2026-12-30
Subject: ab_inventory_stocktaking/IMP: add total and current-store balance filters
- add total and current-store balance filters.
Files changed:
- VALIDATION.md
- changelog.d
- i18n/ar.po
- i18n/ar_001.po
- static/src/stocktaking_window.js
- static/src/stocktaking_window.scss
- static/src/stocktaking_window.xml

Commit: c1964e2a2a9b73a7d989a97cc956d3957207fa78
Author: Mohamed Fawzy
Date: 2026-12-30
Subject: ab_inventory_stocktaking/IMP: show tooltips for window controls
- show tooltips for window controls.
Files changed:
- changelog.d
- static/src/stocktaking_window.xml

Commit: 5af493d9fc75c7f9e75e1698c421b05c457eccaf
Author: Mohamed Fawzy
Date: 2026-12-30
Subject: ab_inventory_stocktaking/IMP: highlight missing counts after draft validation
- highlight missing counts after draft validation.
Files changed:
- changelog.d
- static/src/stocktaking_window.js
- static/src/stocktaking_window.scss
- static/src/stocktaking_window.xml

Commit: 29267110a685ab942113a1c83ca0d03a2f40bfac
Author: Mohamed Fawzy
Date: 2026-12-30
Subject: ab_inventory_stocktaking/IMP: persist local counting drafts and load stock on demand
- persist local counting drafts and load stock on demand.
Files changed:
- README.md
- VALIDATION.md
- __manifest__.py
- changelog.d
- i18n/ar.po
- i18n/ar_001.po
- models/__init__.py
- models/browser_drafts.py
- models/remote_operation.py
- models/stocktaking.py
- remote_protocol.py
- static/src/draft_storage.js
- static/src/draft_workspace.js
- static/src/stocktaking_window.js
- static/src/stocktaking_window.scss
- static/src/stocktaking_window.xml

Commit: d3b44776ce7df4a4ac6acf8cd70a3787580e8c51
Author: Mohamed Fawzy
Date: 2026-12-28
Subject: ab_inventory_stocktaking/DOCS: document branch workflows and validation evidence
- Document Branch counting, remote ownership, recovery and validation evidence.
Files changed:
- README.md
- VALIDATION.md
- changelog.d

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

Commit: e186ea0c4f9e64bf21ffa464fdaeb658c104ea55
Author: Mohamed Fawzy
Date: 2026-12-31
Subject: ab_inventory_stocktaking/FIX: prevent timeouts when rendering large count documents
- Avoid Firefox render timeouts on large cached count documents by indexing
  product balances/variant counts and rendering 100 counting lines per page.
- Keep barcode and missing-count focus on the relevant page, retain all local
  lines and slots, and apply progress, preparation and posting to the whole document.
- Reuse existing English/Arabic navigation labels and verify large IndexedDB
  restores plus upload/replay regressions without clearing browser data.
Files changed:
- README.md
- VALIDATION.md
- changelog.d
- static/src/stocktaking_window.js
- static/src/stocktaking_window.xml

Current changes before commit:
- Match POS result navigation: Down focuses the first result, arrows move
  between cards, and Up from the first result returns to the selected search text.
- Add the focused stock group with Enter and synchronize keyboard/tab focus
  with the highlighted result without intercepting quantity or report controls.
Files changed:
- VALIDATION.md
- changelog.d
- static/src/stocktaking_window.js
- static/src/stocktaking_window.xml
