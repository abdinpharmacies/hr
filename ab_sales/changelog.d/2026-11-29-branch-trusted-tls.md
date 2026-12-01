Recent relevant commit:

- Commit: 397efa5ba9c08e19b72a2f163b70cfea144db4dc
- Author: Hossam Elsheikh
- Date: 2026-11-09T09:45:39+02:00
- Original subject: Revert "feat(ab_sales): support native branch bills, returns, and central inventory status"

Current changes before commit:

- Add required developer metadata during final release packaging; retain the company author.

- Require CA and hostname verification for branch RPC HTTPS connections.
- Remove suppression of untrusted-certificate warnings. Private branch CAs must be installed in the trusted host bundle or supplied through REQUESTS_CA_BUNDLE.
- Increment Abdin Sales to 19.0.4.1.23. Existing source strings and Arabic translations are unchanged.

Files changed:

- ab_sales/__manifest__.py
- ab_sales/models/ab_sales_branch_rpc_config.py
- ab_sales/changelog.d/2026-11-29-branch-trusted-tls.md

Validation:

- See channel_services/VALIDATION.md for transport checks and the isolated branch TLS failure-path check.
- Deployment certificate trust and branch connectivity remain production acceptance gates.
