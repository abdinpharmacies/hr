Current changes before commit:

- Preserve exclusive order/Support target locks while routing transient contention through Odoo's existing five-attempt transaction retry policy.
- Prevent a transient dispatch target lock from being caught as permanent ineligibility and incorrectly moving a queued reply to review.
- Retain target authorization, closure checks, immutable submissions and rollback before retry. Reuse the existing English/Arabic busy-conversation term.
- Add regressions for both target kinds, translated errors, absence of partial replies and preserved queued state. Validate actual dispatch-versus-reply contention with independent PostgreSQL transactions.
- Increment the patch version to 19.0.1.18.5. No schema, public API, payload, lock-strength, retry-budget or acceptance-deadline change.

Files changed:
- __manifest__.py
- models/adapter.py
- tests/test_reply_concurrency.py
- changelog.d/2026-11-30-target-lock-retries.md
