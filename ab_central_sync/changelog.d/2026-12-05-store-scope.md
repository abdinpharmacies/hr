Current changes before commit:

- Remove the store company field and view. Authorize inventory by replica and writer store assignments. Supply separate explicit totals-only stores; scope company-owned model data to the API user’s primary company.

Files changed:
- ab_central_sync/API_SETUP.md
- ab_central_sync/__manifest__.py
- ab_central_sync/changelog.d/2026-12-05-store-scope.md
- ab_central_sync/guide.md
- ab_central_sync/i18n/ar.po
- ab_central_sync/i18n/ar_001.po
- ab_central_sync/models/branch_sales.py
- ab_central_sync/models/enrollment.py
- ab_central_sync/models/gateway.py
- ab_central_sync/models/gateway_policy.py
- ab_central_sync/views/enrollment.xml
- ab_central_sync/workflow.md

Recent commit: ba7b260f4 | emadco88 | 2026-12-05 | ab_central_sync/ UPD
