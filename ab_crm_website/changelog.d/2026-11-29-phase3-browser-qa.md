Current changes before commit:

- Use the repository-local independent-chat browser driver for focused staging acceptance, replacing the unavailable cross-checkout script.
- Keep the normal backend assets and compare financial-record counts around each browser scenario.
- Supply the explicit website target when testing notification acknowledgement.
- Keep private browser evidence and browser dependencies configurable by the isolated staging runner. No runtime, schema, dependency or UI string change.

Files changed:
- tests/test_independent_chats.py
- tests/test_chat_ux.py
- changelog.d/2026-11-29-phase3-browser-qa.md
