# 19.0.1.44.21 — Restore administrator Chatter login compatibility

Developer: Alhassan Hossny

Previous relevant commit: 8bca4443 | Alhassan Hossny | 2026-12-06 | ab_crm_sales_workspace/FIX: restore Sales Chatter beside POS

Current changes before commit:

- Restore the system-administrator exception for the generic CRM service role removed by the standalone-access change.
- Apply the same rule to employee eligibility, while explicitly rejecting dedicated Messaging Service Accounts even when they also have administrator membership.
- Preserve active/internal-user, company, CRM Staff, PIN, throttling and session authorization checks.

Diagnosis:

- Read-only local inspection confirmed `admin` inherits the generic service role through the legacy Message Gateway group.
- Read-only production inspection did not find that role on production `admin`; the demonstrated regression is local and does not establish the cause of a different production user's failure.

Validation:

- Targeted isolated upgrade and `TestStandaloneAccess`: 11 tests, zero failures/errors, on `crm_saved_replies_validation_20261206`.
- Added three local development regressions covering legacy-service administrators, non-admin generic service users and administrator Messaging Service Accounts.
- Existing PIN/throttling/expiry, wrong-browser/company, linked-employee, replay, provider-service scope and POS handoff checks passed.
- Log: `/tmp/crm-chatter-login-tests.log`. The synthetic clone lacks an existing attachment file and emitted filestore read warnings; no browser/media validation is claimed.
- Local development tests remain in the repository-ignored `tests/` directory, excluded from runtime delivery.
- No production writes or service restarts. The operator's local PyCharm process must reload the changed Python code.

Files changed:
- `ab_crm_sales_workspace/models/session.py`
- `ab_crm_sales_workspace/__manifest__.py`
- `ab_crm_sales_workspace/STANDALONE_ACCESS.md`
- `ab_crm_sales_workspace/changelog.d/2026-12-06-admin-chatter-login.md`
- `ab_crm_sales_workspace/tests/test_standalone_access.py` (local development only)
