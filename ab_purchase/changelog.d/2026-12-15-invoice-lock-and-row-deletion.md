379612ab | hager yasser | 2026-12-14 | ab_purchase/FEAT: allow pending invoice line edits while preserving totals

- Introduced submitted invoice line editing with balanced totals and inventory eligibility checks.

Files changed:

- ab_purchase/changelog.d/2026-12-14-submitted-line-edits.md
- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/models/__init__.py
- ab_purchase/models/ab_purchase_line.py
- ab_purchase/models/submitted_edit.py
- ab_purchase/security/record_rules_purchase_header.xml
- ab_purchase/views/ab_purchase_header.xml

Current changes before commit:

- After submission, permit only edits to existing eligible Pending Main purchase lines. Block additions, deletions, reparenting and membership replacement through invoice saves and direct line calls, including administrator operations.
- Permit authorized edits when all lines are Pending Main as well as on mixed invoices. Protect released stock and refresh eligibility when receipt status changes.
- Preserve Net Invoice, Total Cost and Total Tax with atomic validation and inventory synchronization.
- Disable create/delete controls on the submitted purchase table and lock every Basic Data field after submission, including server validation for Pending, Saved and Rejected invoices.
- Keep the previously carrot-authorized Data Entry purchase-line unlink ACL for draft row deletion; submitted deletion is always denied by Python validation.
- Maintain both Arabic catalogs and translate the new add/delete validation message. Preserve existing translation entries.

Files changed:

- ab_purchase/changelog.d/2026-12-15-invoice-lock-and-row-deletion.md
- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/models/submitted_edit.py
- ab_purchase/security/ir.model.access.csv
- ab_purchase/views/ab_purchase_header.xml

Verification:

- Rollback-only checks passed for all-Pending-Main balanced edits, mixed-invoice edits, unchanged totals and rollback of unbalanced edits, creation/deletion/unlink/clear/set rejection, direct-line and source protection, draft-row reparenting rejection, unauthorized access, released-row locking and eligibility refresh after return to main.
- Basic Data changes were rejected for all five fields in Pending, Saved and Rejected states. Combined-view checks confirm readonly Basic Data and disabled submitted create/delete controls.
- Arabic validation and translated view text were verified at runtime. Both catalogs pass msgfmt --check-format; Python/XML syntax and diff whitespace checks pass.
- Targeted ab_purchase upgrade on migrate19_worktree_test_20261129 passed with isolated ports. Existing unrelated registry/schema warnings remain.
- Draft row creation and deletion still pass. All regression fixtures were rolled back.
- Earlier two-session testing confirmed receipt transitions wait for invoice edits; its temporary concurrency fixtures were removed. No production deployment or browser interaction was performed.
- Development records: /tmp/purchase_edit_only_check.py, /tmp/purchase_edit_only_results.txt and /tmp/purchase_edit_only_final_upgrade.log. No development tests are included in the addon package.
