f73158f89 | emad-abdin-180 | 2026-12-29 | ab_branch_api/ FIX for crm

- Exposed Branch-verified selling units and versioned stock groups to Call Center.

Files changed in this module:
- `ab_branch_api/README.md`
- `ab_branch_api/changelog.d/2026-12-29-versioned-callcenter-stock.md`
- `ab_branch_api/models/branch_api.py`
- `ab_branch_api/models/native_v2.py`

Current changes before commit:

- Evaluate replica-restricted promotions through the authenticated native Call Center sale endpoint using replica serial 1.
- Record the authorized origin for the selected promotion before applying it, so the existing sale checks use the same origin throughout posting.

Files changed:
- `ab_branch_api/changelog.d/2026-12-29-native-call-center-promotion-origin.md`
- `ab_branch_api/models/native_v2.py`
- `ab_branch_api/models/source_identity.py`
