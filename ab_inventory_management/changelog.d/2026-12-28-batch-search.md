## 7dcb4c21 — demo-erp19 — 2026-12-27

ab_inventory_management/batch-only corrections, optional product impact review with manager warning, restored batch search, and early affected-branch preview

- Allow managers to approve batch-only corrections and review the impact of product-wide changes.
- Preview affected branches before saving a correction.

Files changed: `__manifest__.py`, `changelog.d/2026-12-27-correction-submission.md`, `i18n/ar.po`, `i18n/ar_001.po`, `models/__init__.py`, `models/correction.py`, `models/recount.py`, `models/release.py`, `models/stock.py`, `models/submission.py`, `security/ir.model.access.csv`, `security/record_rules.xml`, `security/security_groups.xml`, `static/src/correction_form.js`, `static/src/correction_form.xml`, `views/correction.xml`, `views/menus.xml`.

## Current changes before commit:

- Search for a product by name, code or barcode, then filter its batches by ID. Page through current balances or include zero balances for reference.
- Expand each batch to see its stores, units and saved, pending-store and pending-main quantities. Selecting a batch loads its stores without an extra button.
- Show the selected batch price and warn when the POS may use the catalog price. Switching batches clears the previous price, reason, units and recount.
- Preserve recount entries when refreshing the same stock and recheck the stores and balances when saving or submitting. Explain validation failures for each store.
- Keep product-wide impact review optional and preserve the manager warning when switching correction type.
- Select multiple batches across pages, review the selected prices or enter separate store recounts, and remove batches before submitting.
- Apply one selling price or one batch-only unit to the selection in one Central transaction. Keep separate correction records, approvals and Branch follow-up for each batch.
- Refuse stale prices, changed balances and conflicting active requests before completing a bulk change.
- Provide English and Arabic labels for the updated form.

Files changed: `changelog.d/2026-12-28-batch-search.md`, `i18n/ar.po`, `i18n/ar_001.po`, `models/submission.py`, `views/correction.xml`, `static/src/correction_form.js`, `static/src/correction_form.xml`.
