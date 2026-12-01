Current changes before commit:

- Use shared account eligibility in outgoing collection and authorization, retaining target closure and approved-payload checks.
- Own the operation row before marking a queued/leased reply for review. Keep incoming events and lifecycle changes exclusively serialized on their account.
- Increment the patch version to 19.0.1.18.4. No public API, payload, schema, UI string, retry-budget or acceptance-deadline change.

Files changed:
- __manifest__.py
- models/adapter.py
- changelog.d/2026-11-30-dispatch-eligibility.md
