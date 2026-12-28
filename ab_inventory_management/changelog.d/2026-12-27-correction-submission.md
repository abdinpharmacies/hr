## b43609b7 — demo-erp19 — 2026-12-27

feat(ab_inventory_management): let Central propose batch quantity corrections

- Suggest corrected quantities and support versioned Branch confirmation.
- Apply pending quantity differences when the original receipt is saved.

Files changed: `models/recount.py`, `models/stock.py`, `views/correction.xml`, `i18n/ar.po`, `i18n/ar_001.po`, `changelog.d/2026-12-26-batch-fix.md`, `changelog.d/2026-12-27-central-quantity-fix.md`.

## Current changes before commit:

- Add selling-price-only corrections and manager approval of moderator unit recounts.
- Discover affected stores, show stock status, and stage adjustments against the owning receipt or Branch request.
- Preserve historical batch terms and record Branch application in per-store chatter.
- Clear incompatible unit selections when the corrected category changes and report pending stock before reading its historical conversion.

- Add batch-only unit correction with manager approval and preserve the shared product defaults.
- Offer optional product impact review and require a manager warning confirmation before changing shared defaults.
- Restore batch lookup and preview affected stores before saving the draft.

Files changed: `__manifest__.py`, `models/__init__.py`, `models/correction.py`, `models/recount.py`, `models/release.py`, `models/stock.py`, `models/submission.py`, `security/ir.model.access.csv`, `security/record_rules.xml`, `security/security_groups.xml`, `views/correction.xml`, `views/menus.xml`, `static/src/correction_form.js`, `static/src/correction_form.xml`, `i18n/ar.po`, `i18n/ar_001.po`, `changelog.d/2026-12-27-correction-submission.md`.
