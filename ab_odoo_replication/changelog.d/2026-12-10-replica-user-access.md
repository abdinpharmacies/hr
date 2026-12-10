43377f1a | emadco88 | 2026-12-08 | ab_sales/ UPD rename Central connection parameters and update upgrade tooling

- Kept direct replication configuration separate from Sales.

Current changes before commit:

- Check for optional Central Branch-password issuances after ordinary user replication; unavailable features and absent records leave local passwords alone.
- Use the existing API key for all-branches submissions and apply each reset once per Branch. Verify the local password without rewriting a match; a later user change is retained.

Files changed:

- ab_odoo_replication/README.md
- ab_odoo_replication/changelog.d/2026-12-10-replica-user-access.md
- ab_odoo_replication/models/ab_odoo_replication.py
- ab_odoo_replication/models/replica_user_access.py
