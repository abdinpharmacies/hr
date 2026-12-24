b87943cf | emadco88 | 2026-12-24 | ab_transfer/ UPD new UX

- Added the Transfer POS product cards, Advanced Search, stock icons, single-batch lines and IndexedDB draft slots.
- Files changed: `README.md`, `__manifest__.py`, `changelog.d/2026-12-24-transfer-pos-search-and-drafts.md`, `i18n/ar.po`, `i18n/ar_001.po`, `models/pending_receipt.py`, `models/receipt_return.py`, `models/workflow.py`, `static/src/transfer_batch_tools.js`, `static/src/transfer_window.js`, `static/src/transfer_window.scss`, `static/src/transfer_window.xml`.

Current changes before commit:

- Accept quantities typed as numbers, decimals or divisions such as `1/2`, and preserve the expression in IndexedDB and during a stock refresh.
- Round typed decimals to two places before validation and on leaving the Qty field: `0.499` becomes `0.50`, but `0.49` stays `0.49`. Keep explicit divisions exact.
- Show the selected unit's stock-piece conversion, the actual batch stock including fractions, and the transferable amount where they differ.
- Let operators click Submit Transfer to see a specific validation issue. Invalid drafts are not submitted, and valid transfers still post whole stock pieces on the original batch.

Validation: Targeted Odoo upgrade, fractional ledger stock and both Arabic
catalogs checked. Chrome verified quantity expressions across refresh and
IndexedDB reload, UoM hints, specific submit errors, and a mocked successful
six-piece submission from `1/2` of a 12-piece box. The rounding check confirmed
that `0.499` displays as `0.50` and sends 6 pieces, `0.49` does not, and `1/3`
still produces exactly 4 pieces.

Files changed: `README.md`, `changelog.d/2026-12-24-transfer-pos-quantity.md`, `i18n/ar.po`, `i18n/ar_001.po`, `models/pending_receipt.py`, `static/src/transfer_batch_tools.js`, `static/src/transfer_window.js`, `static/src/transfer_window.xml`.
