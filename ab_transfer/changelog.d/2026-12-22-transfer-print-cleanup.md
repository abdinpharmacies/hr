Reference commit: `56e2e7cb3fce9cdca286e603d4d7a083be0ebae7` — Hossam Elsheikh — 2026-12-21
Subject: Revert "ab_transfer/FEAT: add expired items and other transfer reasons"

Current changes before commit:

- Remove duplicate Print Transfer Slip buttons from incoming receipts and outgoing/history details, along with their unused handlers and JavaScript helper.
- Keep Print PDF in Pending Stock and the standard backend Print menu.
- Give Print PDF a centered title, transfer references, sending/receiving stores and signature spaces. Preserve its eight-column table markup, values, CSS and A4 landscape page settings.
- Print all stock-card lines, independently of the on-screen 50-line pagination, using already-authorized loaded data without new transfer requests.
- Reuse existing translated labels; no permission, schema, module-dependency or Central changes.

Files changed:
- `README.md`
- `__manifest__.py`
- `static/src/pending_stock.js`
- `static/src/pending_stock.xml`
- `static/src/pending_stock_presentation.js`
- `static/src/transfer_window.js`
- `static/src/transfer_window.xml`
- `static/src/transfer_slip.js` (removed)
- `changelog.d/2026-12-22-transfer-print-cleanup.md`

Validation:
- Installed ab_transfer successfully in an isolated Odoo 19 database.
- Chrome checks confirmed identical old/new table DOM for 3-line and 71-line English/Arabic documents; generated A4 landscape PDFs and visually inspected the output. All 71 product rows appear in the extracted PDF text.
- Exercised the actual Print PDF handler: blocked-popup notification, header metadata, signature spaces and printing all 71 rows once.
- Loaded English/Arabic Odoo assets with no failed modules; the removed JavaScript helper is absent from the bundle.
- JavaScript/XML and Git whitespace checks passed. Both Arabic translation catalogs passed msgfmt --check-format; all referenced labels already have translations.
- Artifacts are under `/tmp/transfer-print-cleanup/`. No production deployment or commit was performed.
