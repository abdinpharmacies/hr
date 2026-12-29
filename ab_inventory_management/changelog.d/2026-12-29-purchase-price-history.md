f1a76bfa | erp19 | 2026-12-29 09:45:20 +0000 | ab_inventory_management/ FIX error

- Refresh the Batches action without duplicating its list and form views on upgrade.

Files changed:

- ab_inventory_management/__manifest__.py
- ab_inventory_management/changelog.d/2026-12-29-batch-prices.md
- ab_inventory_management/views/batch_price_views.xml

Current changes before commit:

- Save confirmed product selling price changes from purchase invoices in the existing batch revision JSON. Record the original user, time, invoice and status, product, unit, batch IDs and both prices. Direct product edits and previous changes are excluded.
- Store one event on the earliest matching invoice line's batch. Deleting that source removes its history. Recounting preserves history without changing stock version numbers.
- Add Purchase → Reports → Product Price Updates for Purchase Managers in English and Arabic. Support search, filters, grouping, paging and links to invoices and batches.
- Open with all products updated today. Select another date to reload automatically. Keep date ranges and optional search under More filters.
- Exclude price events from ordinary reads and exports. Block direct grouping, ordering and filtering on the raw revision JSON to protect private data.

Files changed:

- ab_inventory_management/__manifest__.py
- ab_inventory_management/changelog.d/2026-12-29-purchase-price-history.md
- ab_inventory_management/i18n/ar.po
- ab_inventory_management/i18n/ar_001.po
- ab_inventory_management/models/__init__.py
- ab_inventory_management/models/price_history.py
- ab_inventory_management/models/recount.py
- ab_inventory_management/static/src/price_history.js
- ab_inventory_management/static/src/price_history.xml
- ab_inventory_management/views/price_history.xml

Verification:

- Isolated install and upgrade, two concurrent confirmations, repeated products, rollback, stale and skipped selections, conflict handling, permissions, exports, grouping, 55-event paging and recount recomputation passed.
- Verified English and Arabic browser navigation and both catalogs with msgfmt --check-format.
- Upgraded ab_inventory_management to 19.0.1.2.3 on erp19. Compared existing revision JSON before and after the upgrade and verified the manager menu, bilingual labels, report and service health. No history was imported.
- Tested daily reporting across products and Cairo midnight boundaries, optional search and returning to all products. Both Arabic catalogs passed msgfmt --check-format.
