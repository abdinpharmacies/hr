Current changes before commit:

- Restore the Odoo 15 rule allowing Purchase Accounting to read other users' claims in account statements. Existing write, create and delete permissions stay unchanged.
- Files changed: `security/record_rules_purchase_claim.xml`, `changelog.d/2026-12-01-claim-read-access.md`.

`79dbcc0f3` | erp19 | 2026-11-27 | ab_purchase/ FIX translation

- Updated Arabic translations.
- Files changed: `i18n/ar.po`, `i18n/ar_001.po`.
