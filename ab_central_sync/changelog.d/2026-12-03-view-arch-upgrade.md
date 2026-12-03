2026bebbf447a5b4bf5331bcf4136611b6512445 | Hossam Elsheikh | 2026-12-02 | ab_central_sync/refactor connection

- Place Central Synchronization directly under Sales configuration.

Files changed:

- ab_central_sync/views/operations.xml

Current changes before commit:

- Add leading whitespace inside the shortage list inherited architecture so Odoo 19 can reload it from the XML source file during upgrades.
- Preserve the existing XPath, button, access group, labels, and view structure.
- Reproduce the original TypeError using the installed Odoo file-loader functions and verify all central view architectures load after the fix.

Files changed:

- ab_central_sync/views/operations.xml
- ab_central_sync/changelog.d/2026-12-03-view-arch-upgrade.md
