# 19.0.1.18.12 — Targeted chatter maintenance

Developer: Alhassan Hossny

Current changes before commit (approved refinement over existing uncommitted work):

- Resolve individual order/support targets including legacy event references before and after message moves.
- Refresh target metadata individually; preserve broad identity/account/alias rebuilds.
- Preload authorized inbox target fields without bypassing record rules or changing chat behavior.

Validation: targeted local upgrade, rollback-only existing-record probes, source/catalog checks, and before/after backend measurements. See `ab_crm_sales_workspace/READ_INDEX.md` for evidence, misses and unobserved scenarios. PyCharm restart remains operator-owned.

Files changed:
- `ab_crm_website/__manifest__.py`
- `ab_crm_website/models/read_index.py`
- `ab_crm_website/changelog.d/2026-12-02-targeted-chatter-maintenance.md`
