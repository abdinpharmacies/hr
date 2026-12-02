Current changes before commit:

- Make Supplier Claims load without calculating VAT that the list does not display.
- Sum claim and VAT amounts in the database instead of loading journal lines into Odoo. Keep the existing accounting rules and VAT total on the claim form.
- Files changed: `models_accounting/ab_purchase_claim.py`, `changelog.d/2026-12-02-supplier-claim-totals.md`.

`b56681a1b` | erp19 | 2026-12-01 | ab_purchase/ FIX missing read-only rule

- Let Purchase Accounting read other users' claims without granting additional write access.
- Files changed: `security/record_rules_purchase_claim.xml`, `changelog.d/2026-12-01-claim-read-access.md`.
