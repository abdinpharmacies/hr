4a193db5 | hager yasser | 2026-12-23 | ab_sales_cashier/FIX: migrate cashier sessions and handover drafts to IndexedDB

Current changes before commit:

- Show the shift handover employee in Cashier Journal Lines and its new read-only detail form.
- Resolve the employee from the linked handover, or the line's own handover entry; leave open shifts empty. Do not substitute the payment employee.
- Compute the employee without sudo or a stored database column. User approved the new nonstored field with `carrot`.
- Add Arabic translations for both language catalogs and bump the module version to 19.0.6.2.1.

Files changed:

- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/models/journal.py
- ab_sales_cashier/views/journal.xml
- ab_sales_cashier/i18n/ar.po
- ab_sales_cashier/i18n/ar_001.po
- ab_sales_cashier/changelog.d/2026-12-29-cashier-journal-details.md

Validation:

- Clean installation and targeted upgrade passed in isolated database codex_cashier_journal_clean_20261229, with no ERROR or CRITICAL log entries.
- ORM checks passed: differing payment/handover employees, handover entry lines, open shifts, dependency invalidation, nonstored field/no SQL column, read-only form structure and expected fields, English/Arabic labels, and public-user read denial.
- Exported the module POT before merging translations; both catalogs passed msgfmt --check-format.
- Local abdin_replica_branch19 has ab_sales_cashier uninstalled and was left unchanged. A cloned database showed pre-existing missing-module dependencies, so final validation used a clean database.
- Test script and logs are in /tmp/verify_cashier_journal.py and /tmp/cashier-journal-*.log. Original translation directory is preserved in /tmp/cashier-journal-module-with-original-translations/.i18n-before-cashier-details.
