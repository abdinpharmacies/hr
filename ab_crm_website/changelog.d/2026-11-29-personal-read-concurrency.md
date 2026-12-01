Current changes before commit:

- Serialize personal read updates on the existing target-preference row rather than the shared messaging account.
- Use the existing named uniqueness retry on simultaneous preference creation; preserve monotonic positions, private invalidations, employee and target isolation.
- Retain account/conversation reply locks, target closure checks and submission deduplication. No schema, API, dependency or UI string change.
- Add a regression rejecting shared-account locking during personal reads and validate actual concurrent first creation and updates in isolated staging.
- Release with the reply eligibility-lock correction in patch version 19.0.1.18.3 and retain author/developer metadata.

Files changed:
- __manifest__.py
- models/targets.py
- tests/test_reply_concurrency.py
- changelog.d/2026-11-29-personal-read-concurrency.md
