# 19.0.1.44.14 — Targeted chatter maintenance

Developer: Alhassan Hossny

Current changes before commit (approved refinement over existing uncommitted work):

- Isolate target journals, distinguish receipt/content/activity refreshes, and preserve shared metadata invalidation.
- Bound cleanup to 100 targets and 1,000 revisions per target with atomic floors and scheduled continuation.
- Batch inbox authorization, reuse request-local branch scope, and bound backfill with a persistent upper cursor.
- Translate the maintenance action in both Arabic catalogs and document measurements and rollout limits.

Validation: targeted local upgrade, rollback-only existing-record probes, source/catalog checks, and before/after backend measurements. See `ab_crm_sales_workspace/READ_INDEX.md` for evidence, misses and unobserved scenarios. PyCharm restart remains operator-owned.

Files changed:
- `ab_crm_sales_workspace/__manifest__.py`
- `ab_crm_sales_workspace/models/read_index.py`
- `ab_crm_sales_workspace/models/workspace.py`
- `ab_crm_sales_workspace/data/read_index_cron.xml`
- `ab_crm_sales_workspace/i18n/ar.po`
- `ab_crm_sales_workspace/i18n/ar_001.po`
- `ab_crm_sales_workspace/READ_INDEX.md`
- `ab_crm_sales_workspace/changelog.d/2026-12-02-targeted-chatter-maintenance.md`
