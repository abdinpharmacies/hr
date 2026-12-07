## Current changes before commit:

- Accept scoped dispatch, receipt, cancellation and return confirmations from
  Branch. Keep their original database serial and IDs in read-only reports.
- Reserve sender stock immediately and keep incoming stock unavailable until
  the destination confirms it. Keep cancelled movements in history.
- Show transfer settings on each replica and report retries without reposting.
- Add Arabic translations for both supported language codes.

Files changed:

- `ab_transfer/{README.md,__init__.py,__manifest__.py}`
- `ab_transfer/models/{__init__.py,document.py,inventory.py,workflow.py}`
- `ab_transfer/security/{security_groups.xml,record_rules.xml,ir.model.access.csv}`
- `ab_transfer/views/transfer.xml`
- `ab_transfer/i18n/{ar.po,ar_001.po}`
- `ab_transfer/changelog.d/2026-12-07-branch-transfer-receiver.md`
