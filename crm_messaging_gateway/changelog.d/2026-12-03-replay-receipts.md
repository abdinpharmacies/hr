# Fresh-queue webhook replay receipts

Current changes before commit:

- Accept optional account-scoped SHA-256 identity and payload receipts from completed historical events.
- Ignore exact historical webhook retries after signature verification; reject changed payloads for an existing historical identity.
- Keep all message payloads and lifecycle tables out of fresh production queues.

Files changed:

- `app/config.py`
- `app/main.py`
- `changelog.d/2026-12-03-replay-receipts.md`

Validation: syntax and whitespace checks; pre-deployment tests waived by operator.
