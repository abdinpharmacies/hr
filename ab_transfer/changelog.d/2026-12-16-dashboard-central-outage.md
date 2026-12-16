c7223322 | emadco88 | 2026-12-16 | ab_transfer/ UPD add dashboard

- Added the store-scoped Transfer Dashboard and shortcuts to existing workflows.

Files changed:

- ab_transfer/README.md
- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-16-transfer-dashboard.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/models/pending_receipt.py
- ab_transfer/static/src/pending_stock.js
- ab_transfer/static/src/pending_stock.xml
- ab_transfer/static/src/transfer_dashboard.js
- ab_transfer/static/src/transfer_dashboard.scss
- ab_transfer/static/src/transfer_dashboard.xml
- ab_transfer/static/src/transfer_window.js
- ab_transfer/static/src/transfer_window.xml
- ab_transfer/views/transfer.xml

Current changes before commit:

- Import UserError in the incoming dashboard projection so Central outages and access denials return an unavailable incoming count while preserving local drafts, outgoing transfers and dispatch totals.
- Preserve the distinction between an empty incoming queue (zero) and an unavailable Central response. Existing UI messages and Arabic translations are reused.

Files changed:

- ab_transfer/models/pending_receipt.py
- ab_transfer/changelog.d/2026-12-16-dashboard-central-outage.md

Verification:

- Read-only ORM checks passed for empty incoming, Central outage, Central access denial, reconnection, unchanged local metrics, normal Branch authorization and the existing Arabic dashboard label.
- No stock or transfer records were changed by these checks. No new fields, dependencies, hooks, access rules or user-facing strings were introduced.
- Regression script: /tmp/transfer-dashboard-outage-test-20261216.py. Read-only test log: /tmp/transfer-dashboard-outage-readonly.log.

- Targeted ab_transfer upgrade and the same regression suite passed in disposable codex_transfer_dashboard_20261216. Cron/queue data were excluded; dependent replication-turn test data were cleared only in that copy to complete foreign-key restoration. The copy and snapshot dump were removed after verification.
- Reloaded odoo19.service; odoo19-queue-runner.service remained active. Live authenticated dashboard HTTP verification returned 200 with local metrics and an available incoming count. Central outage/denial/recovery were simulated only in the read-only regression process.
- Upgrade log: /tmp/transfer-dashboard-upgrade-20261216.log. Isolated regression log: /tmp/transfer-dashboard-isolated-test-20261216.log.
