Current changes before commit:

- Use the shared account eligibility guard consistently through Telegram outgoing collection and authorization overrides. Keep outgoing capability checks and contact-button payload validation unchanged.
- Increment the patch version to 19.0.1.2.1. No public API, payload, schema, UI string, retry-budget or acceptance-deadline change.

Files changed:
- __manifest__.py
- models/account.py
- changelog.d/2026-11-30-dispatch-eligibility.md
