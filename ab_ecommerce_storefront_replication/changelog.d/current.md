# Storefront replication permissions changelog

## Current changes before commit:

- Add an optional auto-installed bridge for the storefront and existing website product replication integration.
- Add the shortage field to the existing administrator writable-field rule without removing website sync status access; grant the new shortage role only the shortage field.
- Retain core replication denial for all other master fields. Eleven focused tests pass with active replication protection, ordinary administrator environments, authorized staff, denied actors, forged context, imports, revocation and company isolation.

Files changed:

- `ab_ecommerce_storefront_replication/__init__.py`
- `ab_ecommerce_storefront_replication/__manifest__.py`
- `ab_ecommerce_storefront_replication/security/shortage_write_rules.xml`
- `ab_ecommerce_storefront_replication/changelog.d/current.md`

No earlier commits exist for this new module. Validation evidence is retained outside the runtime addon under `outputs/validation/shortage-role-20261228`.
