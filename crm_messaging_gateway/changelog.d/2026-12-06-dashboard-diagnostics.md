# 1.9.0 — Dashboard channel capabilities

Previous relevant commit: bd650bf0 | Alhassan Hossny | 2026-12-03 | crm_messaging_gateway/FIX: preserve webhook replay receipts across cutover

Current changes before commit:

- Add per-account effective sending/receiving enablement and reception mode to the authenticated diagnostics payload.
- Preserve the existing account identity object for compatibility with connection tests.
- Report Website reception as exchange, rather than interpreting disabled webhooks as disabled exchange reception.
- Keep credentials, destinations and message content out of diagnostics.

Validation:

- Two capability tests passed for global/per-account disablement, all providers, Website exchange reception and output allowlisting.
- Python syntax passed; Odoo consumer tests verify old/new diagnostic payloads and malformed/unauthorized/unavailable responses.
- Local regression `tests/test_dashboard_capabilities.py` remains excluded by the repository runtime ignore rule.
- No live channel runtime deployment, provider requests or customer messages.

Files changed:
- `crm_messaging_gateway/app/__init__.py`
- `crm_messaging_gateway/app/health.py`
- `crm_messaging_gateway/app/main.py`
- `crm_messaging_gateway/changelog.d/2026-12-06-dashboard-diagnostics.md`
- `crm_messaging_gateway/tests/test_dashboard_capabilities.py` (local development only)
