6dcfae4a | hager yasser | 2026-12-14 | ab_purchase/FIX:  use default cost when purchase history is missing

- Use the Sub Product default cost when purchase invoice history is unavailable.

Files changed:

- ab_purchase/models/ab_purchase_line.py
- ab_purchase/changelog.d/2026-12-14-default-purchase-cost.md

Current changes before commit:

- Allow Data Entry users and managers to add and edit Pending Main lines on submitted Pending invoices, including partially released invoices.
- Validate the complete save atomically: net invoice, Total Cost and Total Tax must remain unchanged at three-decimal precision. Protect header financial details, released lines, shared sources, direct line/source writes and deletion.
- Synchronize pending stock after validation. Replace the purchase source when changing a product or unit to retain immutable recorded batch conversions.
- Serialize invoice edits and receipt transitions through common invoice/inventory locks. Preserve branch-confirmed receipt locks and draft line deletion.
- Add two non-stored UI eligibility fields, scoped readonly behavior, Arabic translations and the explicitly authorized Data Entry record-rule changes. Both restricted changes received carrot authorization.

Files changed:

- ab_purchase/changelog.d/2026-12-14-submitted-line-edits.md
- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/models/__init__.py
- ab_purchase/models/ab_purchase_line.py
- ab_purchase/models/submitted_edit.py
- ab_purchase/security/record_rules_purchase_header.xml
- ab_purchase/views/ab_purchase_header.xml

Verification:

- Rollback-only Odoo scenarios passed for balanced edits/additions, unbalanced rollback, unchanged tax/net invoice, product/unit conversion, Data Entry access, public denial, partial release, released-line protection, deletion, forged context, direct source/line writes, repeated saves and unchanged journal state/membership.
- Arabic validation text and field labels differ from English at runtime. Both catalogs passed msgfmt --check-format; Python/XML syntax and diff whitespace checks passed.
- A two-session receipt write waited for the invoice edit lock. Temporary committed concurrency fixtures were removed separately; ordinary regression fixtures were rolled back.
- Final targeted ab_purchase upgrade on migrate19_worktree_test_20261129 exited 0. Existing missing report models and inconsistent replication modules remain in the log.
- Full accounting submission verification was limited by existing account-posting permissions in the test database; those permissions were not changed.
- Development records: /tmp/submitted_edit_check.py, /tmp/submitted_edit_results.txt, /tmp/submitted_edit_lock_check.log, /tmp/submitted_edit_cleanup.log and /tmp/submitted_edit_final_upgrade.log.
- No deployment or production changes were performed.
