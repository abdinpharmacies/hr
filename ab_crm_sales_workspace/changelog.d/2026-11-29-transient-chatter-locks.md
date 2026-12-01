Current changes before commit:

- Reproduce a valid Telegram browser reply failing while the synthetic gateway holds the account/conversation collection lock.
- Route transient account/conversation lock conflicts through Odoo's existing bounded transaction retry mechanism for all chatter providers, matching the existing website behavior.
- Preserve authorization before locking, lock acquisition, assignment, lifecycle and queue rules. No public API, schema or dependency change. Translate the busy-conversation fallback in both Arabic catalogs and verify English/Arabic runtime text.
- Verify that lock conflicts create no message or outgoing operation and that unauthorized callers are rejected before lock acquisition.
- Increment the runtime patch version to 19.0.1.44.1; retain author/developer metadata and exclude development tests from runtime packaging.

Files changed:
- __manifest__.py
- models/workspace.py
- i18n/ar.po
- i18n/ar_001.po
- tests/test_workspace.py
- changelog.d/2026-11-29-transient-chatter-locks.md
