9d267f6b | emadco88 | 2026-12-06 | ab_purchase: clarify external references on purchases, notices, and supplier claims

- Clarify external reference labels on purchase notices and related records.

Files changed:

- ab_purchase/models/ab_purchase_notice_line.py

Current changes before commit:

- Show zero available quantity until a purchase notice line has a source, preventing the singleton error when adding or clearing a line.
- Preserve the existing quantity conversion and availability calculation for selected sources.

Files changed:

- ab_purchase/models/ab_purchase_notice_line.py
- ab_purchase/changelog.d/2026-12-14-notice-line-availability.md

Verification:

- Rollback-only Odoo checks passed for initial blank-line onchange, mixed blank and selected-source records, clearing a source, denied create access, and authorized onchange access. Selected-source checks used in-memory sources with recorded conversion factors because the test database's existing sources have no initialized factors.
- Targeted ab_purchase upgrade on migrate19_worktree_test_20261129 exited 0. Existing unrelated missing report models and inconsistent replication module states remain in the log.
- No user-facing strings changed; neither Arabic catalog requires updates.
- No business records were retained. Regression script and logs: /tmp/ab_purchase_notice_regression.py, /tmp/ab_purchase_notice_regression.log, /tmp/ab_purchase_notice_upgrade.log.
