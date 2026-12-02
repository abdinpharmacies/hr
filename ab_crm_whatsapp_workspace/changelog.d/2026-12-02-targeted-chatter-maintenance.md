# 19.0.1.9.3 — Targeted chatter maintenance

Developer: Alhassan Hossny

Current changes before commit (approved refinement over existing uncommitted work):

- Capture both old and new message projections for history changes and classify status-only receipts.
- Keep integrated-history immutability, send eligibility and frontend behavior unchanged.

Validation: targeted local upgrade, rollback-only existing-record probes, source/catalog checks, and before/after backend measurements. See `ab_crm_sales_workspace/READ_INDEX.md` for evidence, misses and unobserved scenarios. PyCharm restart remains operator-owned.

Files changed:
- `ab_crm_whatsapp_workspace/__manifest__.py`
- `ab_crm_whatsapp_workspace/models/history.py`
- `ab_crm_whatsapp_workspace/changelog.d/2026-12-02-targeted-chatter-maintenance.md`
