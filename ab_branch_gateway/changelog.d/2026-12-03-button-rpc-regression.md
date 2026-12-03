Current changes before commit:

- Fix Refresh Model Policies and Run Model Sync accepting record IDs from Odoo object buttons instead of raising an unexpected positional-argument error.
- Preserve administrator authorization and existing connection, queue and replication behavior.
- Verify empty and selected list RPC, offline policy refresh, denied access, real HTTP model replication and POS customer recovery in disposable databases.

Files changed:

- ab_branch_gateway/models/submission.py
- ab_branch_gateway/changelog.d/2026-12-03-button-rpc-regression.md

This module has no committed history in this checkout; the existing module import remains staged. Regression entry point: scripts/verify_branch_central_buttons.py.
