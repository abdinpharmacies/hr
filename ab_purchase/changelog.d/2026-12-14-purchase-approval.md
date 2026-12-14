c2f15594 | hager yasser | 2026-12-14 | ab_purchase/FEAT:  Add To Store All button in pending inventory

- Release all remaining Pending Main lines from the receipt.

Files changed:

- ab_purchase/changelog.d/2026-12-14-to-store-all.md
- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/models/ab_inventory_inherit.py
- ab_purchase/views/ab_inventory_header_inherit.xml

Current changes before commit:

- Data Entry can prepare and edit drafts. Purchase Approval includes Data Entry and controls submission and line releases for invoices and purchase notices, plus To Store All for invoices.
- Purchase Cash Accounting, Purchase Accounting, managers and Settings inherit Purchase Approval. A create-only rule permits draft invoices for these roles while keeping Branch User alone restricted.
- Create the empty linked journal with the draft. Check the approver’s account authorization before posting and keep the journal lines under the original journal creator.
- Translate the role, submission button and access messages in both Arabic catalogs.

The same 43 checks passed on a clean installation and an upgrade with existing users. Tests covered separate preparers and approvers, both notice types, invalid totals, missing account authorization, direct method and write attempts, single and bulk release, and Branch receipts. English and Arabic forms and access messages also passed on the upgraded database.

Files changed:

- ab_purchase/__manifest__.py
- ab_purchase/changelog.d/2026-12-14-purchase-approval.md
- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/models/ab_inventory_inherit.py
- ab_purchase/models/ab_purchase_header.py
- ab_purchase/models/ab_purchase_je_header_delegate_common.py
- ab_purchase/models_accounting/ab_accounting_je_inherit.py
- ab_purchase/models_accounting/ab_purchase__header_inherit.py
- ab_purchase/models_accounting/ab_purchase__notice_inherit.py
- ab_purchase/security/ir.model.access.csv
- ab_purchase/security/record_rules_purchase_header.xml
- ab_purchase/security/security_groups.xml
- ab_purchase/views/ab_inventory_header_inherit.xml
- ab_purchase/views/ab_purchase_header.xml
- ab_purchase/views/ab_purchase_notice_header.xml
