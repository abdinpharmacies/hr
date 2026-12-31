9a118756 | emad-abdin-180 | 2026-12-29 | ab_branch_api/ FIX for crm

- Expose versioned stock options and check selling units against the selected batch revision.

Files changed:
- `ab_branch_api/README.md`
- `ab_branch_api/changelog.d/2026-12-29-versioned-callcenter-stock.md`
- `ab_branch_api/models/branch_api.py`
- `ab_branch_api/models/native_v2.py`

Current changes before commit:

- Manually reapply the customer handling from 77fc9924 after the revert in b0713c06.
- Import a missing active customer by exact Central ID during sale submission, verify optional codes and recheck caller access. Lookup stays read-only.
- Allow the same sale to retry when Central is unreachable. Document the contract and translate the messages for both Arabic locales.
- During isolated validation, a rejected sale rolled back the imported customer. The existing replication service subsequently logged a replay error for the missing row.

Files changed:
- `ab_branch_api/README.md`
- `ab_branch_api/changelog.d/2026-12-31-sale-customer-replication.md`
- `ab_branch_api/i18n/ar.po`
- `ab_branch_api/i18n/ar_001.po`
- `ab_branch_api/models/native_v2.py`
