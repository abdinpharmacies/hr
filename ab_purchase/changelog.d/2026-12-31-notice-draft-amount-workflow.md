# Purchase notice draft, batch and amount workflow

## Reference commit

- Commit: `0d1f37fcc35cc42b22f6610884d394b422504bd9`
- Author: erp19 <erp19@abdinpharmacies.com>
- Date: 2026-12-30 16:54:18 +0000
- Original subject: `ab_purchase/ ab_transfer/ UPD allow return even if not the same batch`
- Reuse the deployed alternate-batch correction fields and journal amount adapter.
- Files changed in this module: `models/ab_purchase_notice_header.py`, `models/ab_purchase_notice_line.py`, `models/notice_batches.py`, `models_accounting/ab_purchase__notice_inherit.py`, `views/ab_purchase_notice_header.xml`, `i18n/ar.po`, `i18n/ar_001.po`, `changelog.d/2026-12-30-alternate-return-batches.md`.

## Current changes before commit

- Select any readable batch whose product has a readable purchase line, including batches from another invoice, batches without their own purchase line, and zero Pending Main. Keep the picker domain small and preserve batch/code/barcode/name searches.
- Recheck product access, recorded unit conversion, store authorization and available stock at approval. Prefer pending stock and existing reservations; retain verified saved-stock handling through the owning store ledger.
- Load every missing original invoice line at zero quantity and bonus, including zero-availability lines; preserve entered values and prevent duplicate loading. Saved invoices can be linked to a pending notice.
- Allow empty drafts and individual or confirmed bulk line removal. Serialize draft line and amount edits with approval; deny changes after saved status, posted inventory or a posted journal.
- Suggest the full credit total and tax from readable original invoice prices, discounts, tax and recorded units. Identify missing, unverifiable or ambiguous invoice matches, including equal-price ambiguous matches, for manual confirmation.
- Prefill an unused correction for different-cost batches, keep manual amounts when lines change, and provide an explicit confirmed action to adopt refreshed suggestions.
- Make manual corrections available on every pending notice and use the existing corrected journal amount adapter. Errors show the precise failure, entered amounts and full suggestions when available.
- Maintain both Arabic catalogs and bump `ab_purchase` to `19.0.1.0.8`.

Files changed:

- `ab_purchase/__manifest__.py`
- `ab_purchase/models/__init__.py`
- `ab_purchase/models/ab_purchase_notice_header.py`
- `ab_purchase/models/ab_purchase_notice_line.py`
- `ab_purchase/models/notice_batches.py`
- `ab_purchase/models/notice_amounts.py`
- `ab_purchase/models/notice_edit.py`
- `ab_purchase/views/ab_purchase_notice_header.xml`
- `ab_purchase/i18n/ar.po`
- `ab_purchase/i18n/ar_001.po`
- `ab_purchase/changelog.d/2026-12-31-notice-draft-amount-workflow.md`

## Verification

- At the user's request, final business tests ran on Demo database `erp19`, using uniquely named test documents and transaction rollback: 9 draft checks, 26 posting/access/money checks, and 9 boundary/search/locking checks passed.
- Recreated the reported 30.36 total / 0.00 tax case, rejected -3.14 with entered and suggested values in English and Arabic, and verified exactly one selected-batch stock effect with a balanced 30.36 journal.
- Verified matched-batch manual overrides, ambiguous-match confirmation, insufficient/wrong-store stock rejection, posted-line protection, discount/tax allocation, a 20-small-unit conversion, corrected tax posting and a 0.01 tax line.
- Verified batch ID, product code, barcode and name searches; a pending notice linked to a saved invoice; and lock contention between the deletion guard and approval's header lock, with the existing record unchanged.
- Verified that unverified saved stock is not selected directly. Demo has no native store-ledger fields, so positive saved-stock posting through that optional owning-store integration was not exercised end to end.
- Exported the Odoo 19 POT before updating translations. `msgfmt --check-format` passed against both server catalogs using the available local gettext binary. Runtime Arabic errors, buttons, confirmations and suggestion labels passed.
- After a fresh backup, upgraded only `ab_purchase` on Demo `erp19`, compared table-column snapshots for notice headers, notice lines and product sources (unchanged), restarted Demo and verified `/web/health` returned 200. No Production rollout occurred.
- Demo's existing notice 11229 is a different, already-saved historical document. It was not changed; the reported financial case was recreated with test fixtures rather than hardcoding a notice ID or amount.
- Test scripts and results remain outside the production addon in `/var/tmp/purchase-notice-workflow-20261231`.

## Permission gate

The user explicitly submitted `carrot` after reviewing the existing-role permission change. The follow-up permission commit enables unlink only on purchase notice lines for Purchase Data Entry and applies the existing pending-notice rule to unlink. Header and invoice unlink grants remain unchanged; server guards still deny posted or saved line removal.
