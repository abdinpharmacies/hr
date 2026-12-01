Current changes before commit:

- Reproduce concurrent replies on independent website targets exhausting the shared account's exclusive lock retries.
- Hold a shared account eligibility lock through reply approval and submission storage. Account flag updates still conflict with that lock; conversation, message and target lifecycle locks remain exclusive.
- Preserve authorization before locking, account-disable rejection, target closure checks, sender/session revalidation and the existing five-attempt transaction retry budget.
- Use the existing unique account/event submission ledger for concurrent token collisions. Retry only that named uniqueness conflict; roll back the losing message, operation and audit before a fresh-transaction fingerprint/replay check.
- Add targeted rollback and English/Arabic fallback checks, plus real transaction races for ten independent replies, account deactivation ordering, duplicate replay and cross-target token conflicts.
- Retain the personal read-position correction. Release as 19.0.1.18.3 with author/developer metadata preserved; add the busy fallback to both Arabic catalogs and exclude tests from runtime packages.

Files changed:
- __manifest__.py
- models/adapter.py
- models/media.py
- models/targets.py
- i18n/ar.po
- i18n/ar_001.po
- tests/test_reply_concurrency.py
- changelog.d/2026-11-29-personal-read-concurrency.md
- changelog.d/2026-11-29-reply-eligibility-locks.md
