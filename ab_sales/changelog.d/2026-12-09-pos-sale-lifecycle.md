ba261af4 | emadco88 | 2026-12-08 | ab_sales/ UPD authorize PIN sales and reconcile Branch stock shortages

Current changes before commit:

- Keep POS drafts separate from invoices. A validated Branch submission commits the Pending invoice, local stock movements and queued sync together; failed attempts do not leave new PrePending invoices.
- Replace the POS Retry button with Check Bill. Open the original invoice without resending or restore the editable draft when Branch confirms no invoice exists.
- Protect the original token during submission and draft deletion. Existing bills are not deleted, and approved stock shortages remain eligible for cashier payment and later stock reconciliation.
- Translate the Check Bill workflow in Arabic and Arabic (Worldwide).

Files changed:

- ab_sales/changelog.d/2026-12-09-pos-sale-lifecycle.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/models/ab_sales_pos_api.py
- ab_sales/models/ab_sales_pos_draft_slots.py
- ab_sales/static/src/pos/pos_action.js
- ab_sales/static/src/pos/pos_action.xml

Read-only checks on Branch: draft `47987` returned to editable and deletable status with its item retained, but remained protected while another transaction held its token. Check Bill selected the existing form for invoice `217068` and draft recovery for `47987`. A public user could not access the invoice. No draft, sale, stock movement or payment was created, deleted or resubmitted for these checks.

Deployment verification: the targeted `ab_sales` upgrade loaded successfully and removed zero drafts. An existing Pending shortage invoice (`217111`) remained eligible for cashier settlement. Odoo returned the Arabic Check Bill label for both `ar` and `ar_001`, and Branch HTTP responded after reloading the web service.
