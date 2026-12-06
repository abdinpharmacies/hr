Current changes before commit:

- Clarify external system references in the addon’s user-facing terminology. Includes Arabic translations.

Files changed:
- ab_branch_api/README.md
- ab_branch_api/changelog.d/2026-12-06-external-system-terminology.md
- ab_branch_api/i18n/ar.po
- ab_branch_api/i18n/ar_001.po
- ab_branch_api/models/branch_api.py
- ab_branch_api/models/customer_sync.py
- ab_branch_api/models/sale_validation.py

0687472d3 | emadco88 | 2026-11-11 | NEW INIT from dev-central19

- NEW INIT from dev-central19.

Files changed:
- ab_branch_api/BRANCH_API_BACKEND_INDEPENDENCE_PLAN.md
- ab_branch_api/README.md
- ab_branch_api/__init__.py
- ab_branch_api/__manifest__.py
- ab_branch_api/changelog.d/2026-09-07-branch-api.md
- ab_branch_api/changelog.d/2026-09-09-json2-enrollment.md
- ab_branch_api/changelog.d/2026-09-13-native-db-serial.md
- ab_branch_api/changelog.d/2026-09-15-shared-sales-api.md
- ab_branch_api/changelog.d/2026-09-16-api-only-callcenter.md
- ab_branch_api/changelog.d/2026-09-17-automatic-bill-recovery.md
- ab_branch_api/changelog.d/2026-09-17-callcenter-only-bills.md
- ab_branch_api/changelog.d/2026-09-17-callcenter-order-status.md
- ab_branch_api/changelog.d/2026-09-17-recovery-readonly-access.md
- ab_branch_api/changelog.d/2026-09-17-recovery-zero-serial.md
- ab_branch_api/changelog.d/2026-10-07-automatic-callcenter-sale-posting.md
- ab_branch_api/changelog.d/2026-10-08-protected-branch-sale-submission.md
- ab_branch_api/changelog.d/2026-10-12-callcenter-validation.md
- ab_branch_api/changelog.d/2026-10-12-native-return-recovery.md
- ab_branch_api/changelog.d/2026-10-12-return-header-reuse.md
- ab_branch_api/changelog.d/2026-10-15-backend-independence.md
- ab_branch_api/changelog.d/2026-10-18-description-rendering.md
- ab_branch_api/changelog.d/2026-10-18-empty-sales-store-access.md
- ab_branch_api/changelog.d/2026-10-20-callcenter-parity.md
- ab_branch_api/changelog.d/2026-10-26-sales-channel-submission.md
- ab_branch_api/changelog.d/2026-10-28-force-id-sale-references.md
- ab_branch_api/changelog.d/2026-10-28-internal-customer-registration.md
- ab_branch_api/changelog.d/2026-10-29-legacy-pos-invoice-returns.md
- ab_branch_api/changelog.d/2026-10-29-submission-source-identity.md
- ab_branch_api/i18n/ar.po
- ab_branch_api/i18n/ar_001.po
- ab_branch_api/models/__init__.py
- ab_branch_api/models/branch_api.py
- ab_branch_api/models/callcenter_origin.py
- ab_branch_api/models/callcenter_services.py
- ab_branch_api/models/credentials.py
- ab_branch_api/models/customer_sync.py
- ab_branch_api/models/guarded_sales.py
- ab_branch_api/models/reconciliation.py
- ab_branch_api/models/routing.py
- ab_branch_api/models/sale_metadata.py
- ab_branch_api/models/sale_validation.py
- ab_branch_api/models/source_identity.py
- ab_branch_api/models/summary.md
- ab_branch_api/security/ir.model.access.csv
- ab_branch_api/views/api_views.xml
