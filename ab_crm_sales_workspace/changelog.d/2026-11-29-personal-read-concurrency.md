Current changes before commit:

- Replace the conversation-wide read acknowledgement write/lock with serialization on the existing personal conversation/user/employee read-position row.
- Retry only the named reader uniqueness conflict on simultaneous first creation through Odoo's unchanged transaction retry policy; retain monotonic positions and authorization before privileged access.
- Preserve explicit conversation write authorization, reply account/conversation locking and all session, branch/company and lifecycle checks. No schema, API, dependency or UI string change.
- Add regressions for personal locking, preserved write authorization and targeted uniqueness conflicts; retain independent employee position checks and validate actual concurrent transactions in disposable staging.
- Resolve each refresh wave independently and coalesce a follow-up in the background, so continuous invalidations cannot hold the queued-reply composer busy. Preserve navigation/session guards and surface follow-up errors. Verify the promise starvation regression before and after the fix.
- Increment the patch version to 19.0.1.44.2 and retain author/developer metadata.

Files changed:
- __manifest__.py
- models/workspace.py
- tests/test_workspace.py
- static/src/workspace.js
- changelog.d/2026-11-29-personal-read-concurrency.md
