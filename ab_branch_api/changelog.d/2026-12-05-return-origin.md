Current changes before commit:

- Resolve external invoice numbers to one same-store sale before creating call-center returns. Return E-Plus numbers on the legacy API and local sale IDs on the native API.
- Reject missing or ambiguous local source matches instead of attaching a different invoice.

Files changed:

- ab_branch_api/changelog.d/2026-12-05-return-origin.md
- ab_branch_api/i18n/ar.po
- ab_branch_api/i18n/ar_001.po
- ab_branch_api/models/branch_api.py
- ab_branch_api/models/callcenter_services.py
- ab_branch_api/models/central_inventory.py

e8e0527f2 | Hossam Elsheikh | 2026-11-05 | feat(ab_branch_api): adapt callcenter sales to branch-owned bills and central inventory status

- Adapted call-center sales to branch-owned bills and Central inventory status.

Files changed:

- ab_branch_api/__manifest__.py
- ab_branch_api/changelog.d/2026-11-05-role-split.md
- ab_branch_api/i18n/ar.po
- ab_branch_api/i18n/ar_001.po
- ab_branch_api/models/__init__.py
- ab_branch_api/models/branch_api.py
- ab_branch_api/models/central_inventory.py
- ab_branch_api/workflow.md
