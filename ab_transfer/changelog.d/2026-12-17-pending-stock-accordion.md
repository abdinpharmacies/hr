44cc0c8a | emadco88 | 2026-12-17 | ab_transfer/ UPD remove inventory logic

- Show purchase, transfer, reservation, and standalone stock in the shared inventory cards.
- Show existing store-scoped selling prices in the shared card table.

Files changed:

- ab_transfer/README.md
- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-17-pending-stock-cards.md
- ab_transfer/models/__init__.py
- ab_transfer/models/pending_receipt.py
- ab_transfer/models/pending_stock_display.py
- ab_transfer/models/workflow.py
- ab_transfer/static/src/pending_stock.js
- ab_transfer/static/src/pending_stock.xml

Current changes before commit:

- Collapse the Branch POS Pending Stock cards into summaries. Expand one card at a time.
- Keep one vertical scroll area, with sticky column headings on desktop and sideways table scrolling on narrow screens.
- Show document actions above the lines, preserve the open card when loading more results, and keep the card open during review.

Files changed:

- ab_transfer/changelog.d/2026-12-17-pending-stock-accordion.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/static/src/pending_stock.js
- ab_transfer/static/src/pending_stock.scss
- ab_transfer/static/src/pending_stock.xml
