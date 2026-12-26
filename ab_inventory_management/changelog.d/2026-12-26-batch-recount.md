## d6b04d03b — Hossam Elsheikh — 2026-12-25

ab_inventory_management/enforce batch hold and process POS corrections

- Keep batch holds effective locally and add correction actions to the POS transfer screen.

## Current changes before commit:

- Receive signed recount adjustments only in Inventory Management, using existing receive permission.
- Apply the adjustment and the exact Central batch revision atomically; retain the original batch and retry receipt acknowledgement without a second deduction.
- Include Odoo's module marker on the translated held-batch dispatch error.

Files changed: `models/__init__.py`, `models/quarantine.py`, `models/recount.py`,
`static/src/batch_holds.js`, `static/src/batch_holds.xml`, `i18n/ar.po`, `i18n/ar_001.po`,
`changelog.d/2026-12-26-batch-recount.md`.
