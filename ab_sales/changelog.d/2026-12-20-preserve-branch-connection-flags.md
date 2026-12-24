# Preserve saved Branch connection posting flags

Recent module commit: 6d0a2f86 | Alhassan Hossny | 2026-12-20 | ab_sales/fix: refresh native bills independently of historical Branch connections

Current changes before commit:

- Restore the legacy posting flag field on Branch connections so existing saved values remain available after the native sales upgrade.

Files changed:

- `ab_sales/models/ab_sales_branch_rpc_config.py`
- `ab_sales/changelog.d/2026-12-20-preserve-branch-connection-flags.md`
