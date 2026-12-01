Current changes before commit:

- Use the shared account eligibility guard through WhatsApp collection and authorization wrappers, preserving sender session, branch/company, customer-window and immutable-content checks.
- Keep intake, canonical history projection, destination matching and provider-status behavior unchanged.
- Increment the patch version to 19.0.1.9.1. No public API, payload, schema, UI string, retry-budget or acceptance-deadline change.

Files changed:
- __manifest__.py
- models/gateway.py
- changelog.d/2026-11-30-dispatch-eligibility.md
