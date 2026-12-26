458f5a1d | emadco88 | 2026-12-24 | ab_transfer: support fractional POS quantities and submit validation

- The Transfer POS already accepts decimal and division entry and validates whole stock pieces at submission.
- Added submit-time checks for quantities, batch availability, and duplicate source batches.

Files changed: `README.md`, `changelog.d/2026-12-24-transfer-pos-quantity.md`, `i18n/ar.po`, `i18n/ar_001.po`, `models/pending_receipt.py`, `static/src/transfer_batch_tools.js`, `static/src/transfer_window.js`, `static/src/transfer_window.xml`.

Current changes before commit:

- Paste Excel or CSV into a shared preview for ordinary transfers and returns against a selected receipt. Apply only available quantities; review shortfalls on the same rows.
- Use the product's default sales unit for new transfer lines and pasted quantities. Preserve existing draft units and receipt limits.
- Cache pasted text in IndexedDB by draft slot or receipt and clear it independently of the lines.
- Open the Transfer POS catalog with **In Stock Only** enabled by default.

Files changed: `README.md`, `__manifest__.py`, `changelog.d/2026-12-26-transfer-paste.md`, `i18n/ar.po`, `i18n/ar_001.po`, `models/pending_receipt.py`, `models/receipt_return.py`, `static/src/transfer_paste_dialog.js`, `static/src/transfer_paste_dialog.xml`, `static/src/transfer_paste_tools.js`, `static/src/transfer_window.js`, `static/src/transfer_window.xml`.
