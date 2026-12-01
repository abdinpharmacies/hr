Current changes before commit:

- Deduplicate concurrent WhatsApp viewers through the existing unique account/message receipt ledger instead of locking the shared conversation.
- Convert only that named uniqueness collision into an unchanged bounded transaction retry; propagate other integrity failures.
- Preserve provider eligibility, expiry, actor attribution, receipt lease and status handling. No schema, API, dependency or UI string change.
- Validate receipt deduplication with actual separate transactions and retain the existing receipt lifecycle/security regressions.
- Route transient service-account lock conflicts through Odoo’s existing bounded transaction retry mechanism, preserving account authorization before locking and the outgoing lease/receipt checks. A rapid-reply workload reproduced rejected initial durable acknowledgements that blocked FIFO drainage until recollection. No retry budget or lease duration changed.
- Increment the patch version to 19.0.1.12.1 and retain author/developer metadata.

Files changed:
- __manifest__.py
- models/read_receipts.py
- models/messaging.py
- tests/test_messaging.py
- changelog.d/2026-11-29-concurrent-read-receipts.md
