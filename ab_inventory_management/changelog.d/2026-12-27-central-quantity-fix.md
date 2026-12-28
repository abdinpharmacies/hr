## 0a59dd29 — demo-erp19 — 2026-12-26

Allow removing stores from draft inventory corrections

- Allow a manager to remove individual store lines while a correction is still a draft.

Files changed: `models/correction.py`, `views/correction.xml`, `i18n/ar.po`, `i18n/ar_001.po`, `changelog.d/2026-12-26-draft-store-removal.md`.

## Current changes before commit:

- Suggest a corrected quantity from the conversion ratio, preserve package pricing, and show the value impact of Central overrides.
- Let Central send a versioned signed proposal for Branch confirmation. Keep rejection reasons and allow review and resubmission.
- Apply pending quantity differences only during the original receipt, without rewriting the source documents or crediting stock early.

Files changed: `models/recount.py`, `models/stock.py`, `views/correction.xml`, `i18n/ar.po`, `i18n/ar_001.po`, `changelog.d/2026-12-27-central-quantity-fix.md`.
