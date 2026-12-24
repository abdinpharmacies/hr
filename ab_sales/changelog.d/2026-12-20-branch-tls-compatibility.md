Commit: 4d488011
Author: Alhassan Hossny
Date: 2026-12-20
Original commit subject: ab_sales/fix: restore Branch RPC certificate compatibility

- Restored certificate bypass for Branch RPC calls to support existing ZeroTier addresses.
- Branch server identity is no longer verified when sending API keys.

Files changed:
- ab_sales/models/ab_sales_branch_rpc_config.py

Commit: 6deea8ae
Author: Alhassan Hossny
Date: 2026-12-20
Original commit subject: ab_sales/FIX: enforce trusted TLS for branch RPC connections

- Required trusted certificates for Branch RPC calls.

Files changed:
- ab_sales/models/ab_sales_branch_rpc_config.py
- ab_sales/__manifest__.py
- ab_sales/changelog.d/2026-11-29-branch-trusted-tls.md
- ab_sales/changelog.d/2026-12-01-production-delivery.md
