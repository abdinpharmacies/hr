d3d900b94 | emadco88 | 2026-12-18 | ab_transfer/ UPD pagination for Pending Stock

- Paginate long stock cards and print every line of a selected card.

Files changed:

- `__manifest__.py`, `i18n/ar.po`, `i18n/ar_001.po`, `changelog.d/2026-12-18-pending-stock-pagination.md`
- `static/src/pending_stock.js`, `static/src/pending_stock.xml`, `static/src/pending_stock_presentation.js`

Current changes before commit:

- Opening an unmatched Pending Stock transfer card loads the remaining receipt pages only until the existing receipt is found or the list ends.
- Keep unmatched cards read-only and preserve the existing receive permissions and Central confirmation.
- Keep the current page available for retry when a subsequent lookup fails.

Files changed:

- `static/src/pending_stock.js`, `static/src/pending_stock.xml`
- `changelog.d/2026-12-26-pending-transfer-lookup.md`
