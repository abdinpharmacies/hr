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

Current changes before commit:
- Fit all count-table columns to the available width as the sidebar opens,
  retaining the quantity, unit, price, batch, expiry, expected and difference fields.
- Animate sidebar opening and closing with the POS 180ms width/padding transition;
  retain the existing reduced-motion override.
- Match the POS sidebar with persistent numbered slots, two-column cards,
  ten-slot pages, Empty/Ready/Used counters, create/restore and upload controls.
- Add confirmed local-only document removal with pending-delivery, uploaded,
  posted, conflict, stock-group dependency and stale-context protection. Preserve
  native count order, slot reuse, IndexedDB version checks and Arabic/RTL layouts.
- Make native opening lightweight: retain IndexedDB drafts, search 24 products
  on demand, defer display totals and initialize other stores only on selection.
  Keep explicit full Preload and the existing remote owner protocol; protect
  incomplete offline barcodes from automatic product selection.
- Page server document headers and load selected details/Ready dependencies on
  demand; retain ordered projections, cached outage browsing and recovery locks.
- Refresh recount evidence by explicit product ID, preserve stock-read timestamps
  and document measured native startup improvement from 16.689s to 0.034s.
- Keep a visible red outline around each count-row remove button.
- Replace the Documents popup with a POS-style section: searchable/filterable
  document cards, 20-per-page navigation and read-only count details. Keep browser
  drafts local and fetch native server headers/details only when requested,
  preserving local edits and cached outage access.
- Match the POS row icons with cached stock/report, centered barcode and expected
  stock/cart; move Recount to the refresh icon and add draft-only local row removal.
- Add Documents below Save All to Store: search the selected store's loaded
  sessions/documents, including browser drafts, and reopen them in the workspace.
- Match count rows to POS with Counted beside Product, compact quantity controls,
  read-only unit/price styling, blue batch pills and an accessible recount icon.
- Match the POS two-column action layout with a compact green Save to Store
  icon, secondary draft/save-all buttons and accessible recount/correction icons.
- Keep product-search results empty on opening and when the query is blank;
  start on-demand/cached lookup only after typing, preserving explicit preload.
- Match the POS product-card arrangement with Current from the group's Expected,
  compact price/currency, local report and cached aggregate balances. Reuse the
  normal-permission POS cache reader after search results; keep unknown totals
  explicit and display only previously loaded stores in the cached report.
- Move Counted beside Product and rename Prices to Batch Group.
- Match the POS workspace layout and controls inside this module: compact
  document slots with integrated upload, summary counters, product cards,
  inline price/type/stock filters, count table and batch-group pills.
- Highlight/focus a count row on selection and return to search with Enter;
  preserve barcode focus, 0.1 spinner steps and existing local/save workflows.
- Add English/Arabic details and return-to-search labels; verify desktop,
  compact and RTL layouts with the module's own components and styles.
- Display UoM from recorded batch uom_sales_id and convert Price, Expected,
  Counted and differences for presentation while retaining reference-unit
  allocation and requests. Include recorded unit conversion in stock proofs.
- Load permitted catalog barcodes on demand or explicit Preload; Barcode mode
  adds a verified unique scan directly and focuses Counted without an extra Enter. Preserve
  shared-code choices and existing counts on repeated scans. Keep unverified
  catalog counts in local Draft for review and block database/stock submission.
- Set Counted input arrow increments to 0.1.
- Render the counting window before awaiting the lightweight startup read,
  keeping editing locked during initialization instead of leaving the Odoo action blank.
- Keep draft edits, prepared counts, projections and visited data in IndexedDB;
  fetch uncached search, document details and recount evidence only on demand.
- Make Save Draft durably prepare a complete local document, remove the
  separate Mark Ready control, and project earlier local prepared counts.
- Add optional cloud upload on each document card; upload a database draft or
  Ready proposal without posting stock. Only explicit upload/store actions write.
- Validate owner/store/company, products, stock tokens, revisions and expected
  projections before native atomic posting; preserve exact shortage recovery.
- Persist immutable browser request identities, durable owner receipts and
  explicit rejection/acknowledgment recovery; prevent cross-tab overwrites.
- Flag held or unverifiable groups for review without blocking other groups;
  support local storage failure retry and retain uncertain deliveries locked.
- Preserve Advanced Search using permitted product metadata, automatic lookup,
  Counted selection and POS Prices badges. Restore the original plain progress
  bar and keep cloud upload inside each document slot.
- Maintain both Arabic catalogs and document native, remote, protocol and real
  IndexedDB browser validation. Keep PostgreSQL fields/security/dependencies
  unchanged in the implementation; the approved dependency upgrade was test-only.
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
