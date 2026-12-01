Current changes before commit:

- Keep exclusive account serialization for intake; use shared account eligibility guards for dispatch, durable acknowledgement and delivery reporting, preserving account disablement ordering and authorization before locking.
- Lock the FIFO operation and receipt row explicitly before issuing a lease; a busy head returns no lease. Preserve attempt, lease, receipt and immutable-content validation.
- Add regressions for busy FIFO ownership and preserve the targeted account-conflict retry test. Validate overlapping dispatch/approval, blocked disablement, exclusive intake and simultaneous collectors with real PostgreSQL transactions.
- Preserve the dedicated service role: account read ACLs and the existing service identity/provider/company/branch membership checks authorize dispatch without granting staff access to CRM Branch records.
- Translate the shared eligibility busy fallback in both Arabic catalogs and verify the same error in English and Arabic after fresh installation and POT export.
- Increment the patch version to 19.0.1.12.3. No public API, payload, schema, retry-budget or acceptance-deadline change.

Files changed:
- __manifest__.py
- models/messaging.py
- models/read_receipts.py
- tests/test_messaging.py
- i18n/ar.po
- i18n/ar_001.po
- changelog.d/2026-11-30-dispatch-eligibility.md
