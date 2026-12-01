# ab_purchase

cc6d36b6 | emadco88 | 2026-11-23 | ab_purchase/ FIX refs

- Updated accounting references used by the supplier balance report.

Files changed:

- ab_purchase/changelog.d/2026-11-23-account-guide-references.md
- ab_purchase/models/ab_purchase_je_header_delegate_common.py
- ab_purchase/models/ab_purchase_notice_header.py
- ab_purchase/models_accounting/ab_accounting_je_inherit.py
- ab_purchase/models_accounting/ab_purchase__header_inherit.py
- ab_purchase/models_accounting/ab_purchase__notice_inherit.py
- ab_purchase/models_accounting/ab_purchase_claim.py
- ab_purchase/models_accounting/ab_purchase_report_wizard.py

Current changes before commit:

- Run the supplier balance report against posted journal lines and exclude settled claims using the claim model’s computed total. Preserve the existing purchase journals and claim links.

Files changed:

- ab_purchase/models_accounting/ab_purchase_report_wizard.py
- ab_purchase/changelog.d/2026-11-29-supplier-balances.md
