Current changes before commit:

- Post separate balanced Short/Over variance pairs and treasury transfer pairs for valid cashier handovers. The carried amount is the counted amount less transfers.
- Keep the draft open without writing any journal entry when counts are missing, the cutoff is outdated, or a transfer exceeds the counted amount. Do not restore a draft from the pre-reset cache.
- Verified the earlier handover values against the live account catalog in a read-only check. They produce six lines balanced to zero, carrying EGP 200 in cash and EGP 168 in Visa.

Files changed:

- ab_sales_cashier/HANDOVER.md
- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-10-balanced-handover.md
- ab_sales_cashier/i18n/ar.po
- ab_sales_cashier/i18n/ar_001.po
- ab_sales_cashier/models/journal_workflow.py
- ab_sales_cashier/static/src/cashier/drawer_dialog.xml
- ab_sales_cashier/static/src/cashier/handover_draft_cache.js

Branch 1 deployment: 19.0.6.0.1 is installed on `abdin_replica19`. Both services restarted successfully. A real internal-only PIN session and the Arabic opening action passed read-only checks. No new journal entry was created during validation.

3f857e3a | emadco88 | 2026-12-10 | ab_sales_cashier/ UPD remove redundant models

- Derived drawer state from the journal and moved unconfirmed counts to browser drafts.

Files changed (handover implementation):

- ab_sales_cashier/models/journal_workflow.py
- ab_sales_cashier/static/src/cashier/handover_draft_cache.js
