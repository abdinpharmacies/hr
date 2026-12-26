43377f1a | emadco88 | 2026-12-08 | ab_sales/ UPD rename Central connection parameters and update upgrade tooling

- Kept direct replication configuration separate from Sales.

Current changes before commit:

- Check for optional Central Branch-password issuances after ordinary user replication; unavailable features and absent records leave local passwords alone.
- Use the existing API key and recheck submitted passwords on newer Central user timestamps only when reset is enabled. Support existing administrator and low-ID accounts without changing built-in user replication. Preserve receipts and retry interrupted checks.

Files changed:

- ab_odoo_replication/README.md
- ab_odoo_replication/changelog.d/2026-12-10-replica-user-access.md
- ab_odoo_replication/models/ab_odoo_replication.py
- ab_odoo_replication/models/replica_user_access.py
