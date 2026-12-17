186ccc85 | Hossam Elsheikh | 2026-12-17 | ab_transfer/improve pending stock window

- Collapse and expand pending stock cards with sticky headings and consistent scrolling.

Files changed:

- ab_transfer/changelog.d/2026-12-17-pending-stock-accordion.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/static/src/pending_stock.js
- ab_transfer/static/src/pending_stock.scss
- ab_transfer/static/src/pending_stock.xml

Current changes before commit:

- Show the available quantity next to each batch number in the Source Batch selector, for example 2820399 — 12 Pieces, using the existing batch.pieces value.
- Retain original batch option IDs, selection handling, duplicate exclusion and transfer quantity limits.
- Reuse the existing English Pieces source and Arabic القطع translations in both catalogs; introduce no new strings, fields, dependencies, hooks or security changes.

Files changed:

- ab_transfer/changelog.d/2026-12-17-source-batch-availability.md
- ab_transfer/static/src/transfer_window.xml

Verification:

- XML and option-value checks pass. Actual TransferWindow batch-choice and changeBatch checks preserve per-batch availability, duplicate exclusion and quantity clamping.
- Backend assets compile using the existing local abdin_replica_branch19 database. Both Arabic language catalogs provide the Pieces translation at runtime.
- Targeted ab_transfer upgrade on isolated ports 5069/5072 is blocked by an existing missing XML ID, ab_inventory.model_ab_inventory_header, in security/record_rules.xml:36. This failure occurred before the template edit was applied; unrelated security/database metadata was not repaired.
- Evidence outside the addon: /tmp/branch19-batch-quantity-check.cjs, /tmp/branch19-batch-quantity-assets-results.txt and /tmp/branch19-batch-quantity-upgrade.log. Original foreign-owned addon preserved at /tmp/branch19-batch-label-addon-lknkrl33/original.
- Local change only; no remote deployment, commit or PyCharm process restart.
