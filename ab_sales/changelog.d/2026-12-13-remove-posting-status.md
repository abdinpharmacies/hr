# Remove cached posting status from Branch connections

Recent module commit: 04a8c5cc | Alhassan Hossny | 2026-12-08 | ab_sales/fix: label product balance button

Current changes before commit:

- Remove the stored Posting Allowed field and connection form indicator.
- Keep stock readiness as the native write precheck and let Branch enforce operation permissions.
- Update the Branch connection guide for the revised flow.

Files changed:

- `ab_sales/BRANCH_API_WORKFLOW.md`
- `ab_sales/models/ab_sales_branch_rpc_config.py`
- `ab_sales/views/ab_sales_branch_rpc_config_views.xml`
