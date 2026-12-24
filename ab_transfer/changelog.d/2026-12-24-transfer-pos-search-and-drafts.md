32d54866f | emadco88 | 2026-12-23 | ab_transfer: Receive zero-quantity batch registrations

- Pending Stock can confirm a verified zero-quantity batch registration without crediting sellable stock.
- Files changed: `models/pending_stock_display.py`, `models/standalone_receipt.py`, `models/workflow.py`, `static/src/pending_stock.js`, `i18n/ar.po`, `i18n/ar_001.po`, `changelog.d/2026-12-23-zero-opening-registration.md`.

Current changes before commit:

- Add name and exact-code priority, barcode scans, and transfer-specific keyboard shortcuts. Advanced Search combines price/type/in-stock shortcuts with Odoo's custom filter editor.
- Match Sales POS stock icons: check the source-store ledger on demand or open the store breakdown from the cached total.
- Card clicks and Duplicate add a new line only from another unused, in-stock batch. Quantity entry defaults to the largest UoM; each line shows its exact batch reference, expiry and largest-unit balance. Distribution keeps one line per batch.
- Keep ten ordinary draft slots in IndexedDB. Only submission creates the transfer document and stages its original dispatch request; retries use the same identity.
- Keep the existing permissions and receipt, reservation and request-linked workflows. No new database tables, dependencies or hooks.

Validation: Clean local Odoo install and targeted upgrade; catalog, custom-domain
and duplicate-batch checks against fixture records; stock and retry checks with
mocked Central. Chrome verified card and keyboard selection, exhaustion,
duplication, native and quick filters, both stock icons, distribution, scanner
keystrokes, IndexedDB reload and Arabic UI. Both Arabic PO files passed format
validation.

Files changed:

- `README.md`, `__manifest__.py`
- `i18n/ar.po`, `i18n/ar_001.po`
- `models/pending_receipt.py`, `models/receipt_return.py`, `models/workflow.py`
- `static/src/transfer_batch_tools.js`, `static/src/transfer_window.js`, `static/src/transfer_window.scss`, `static/src/transfer_window.xml`
- `changelog.d/2026-12-24-transfer-pos-search-and-drafts.md`
