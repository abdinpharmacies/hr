# Validation — 2026-12-02

Source: `/opt/odoo19/worktrees/callcenter19`, branch `callcenter19`.
Interpreter: `/opt/odoo19/venv19/bin/python`.
Server: `/opt/odoo19/server/odoo-bin`.
Addons: `/opt/odoo19/server/addons,/opt/odoo19/worktrees/callcenter19`.

## Server tests

- Fresh install into `crm_dashboard_clean_20261202`: **9 passed, 0 failed,
  0 errors**. Log: `/tmp/crm-dashboard-clean.log`.
- Targeted upgrade in `crm_dashboard_validation_20261202`: **9 passed, 0 failed,
  0 errors**. Log: `/tmp/crm-dashboard-verified.log`.
- Used `-i ab_crm_dashboard` / `-u ab_crm_dashboard`,
  `--test-tags=/ab_crm_dashboard --stop-after-init --no-http`,
  `--http-port=5069 --gevent-port=5072 --workers=0 --max-cron-threads=0`.
  Data directories and logs were under `/tmp`.
- Tests cover message/note counts, separate website targets, repeated order
  revisions, current delivery issues independent of date, timezone boundaries,
  pagination, active employees, agents/managers/admins, forbidden branches,
  channels and companies, public/service accounts, malformed RPC parameters and
  absence of per-record detail query growth.

Odoo reports 11 statistics entries including setup/teardown; its result summary
reports the actual nine test methods. Earlier fixture runs were corrected and
superseded by these results. Existing dependency warnings and a websocket request
during shutdown are separate from the passing module test summary.

## Frontend and translations

HOOT at `/web/tests?filter=ab_crm_dashboard&headless&loglevel=2`: **5 passed**,
14 assertions. Covers serialized refreshes/stale responses, failure recovery,
completion after unmount, duplicate-free pagination and exact website action
context. Existing unrelated custom POS patches failed during global test setup;
the isolated database's `web.assets_unit_tests_setup` excluded unrelated custom
JS. No production source or backend asset bundle was changed for this isolation.

Rendered the actual OWL client action in English and Arabic (`ar_001`), including
desktop width 1366 and mobile width 390. Verified RTL direction, translated
labels, no horizontal mobile overflow, current metric values and accessible
day summaries. Verified 25 → 32 detail pagination, focus restoration to the chart
button after closing, and conversation navigation opening the existing employee
PIN dialog. The exact website target is additionally checked by API and HOOT tests;
an end-to-end website conversation after PIN entry was not exercised.

Both Arabic catalogs pass `msgfmt --check-format`. Odoo POT export provided the
references/markers; `/web/webclient/translations?mods=ab_crm_dashboard&lang=ar_001`
returned the module and 51 frontend terms. No new UI strings were added to the
existing workspace addon. Python AST, XML parsing and `git diff --check` pass.

## Query measurements and packaging

Synthetic validation data: one phone conversation, 32 canonical messages.
After warming model/rule caches and invalidating record caches between calls:

| Request | SQL queries | Elapsed time |
| --- | ---: | ---: |
| Overview | 18 | 25.44 ms |
| Message details, 1 row | 8 | 7.49 ms |
| Message details, 25 rows | 8 | 7.72 ms |

These are local smoke measurements, not production-volume performance claims.
Date indexes support the scoped ingestion queries. The regression suite also
compares query growth for one versus 25 detail rows.

The runtime ZIP contains `ab_crm_dashboard` and the compatible updated
`ab_crm_sales_workspace`, with tests/caches excluded and the test-only manifest
bundle removed. Development tests remain in the checkout. No live installation,
commit or user-process restart was performed. Temporary servers were stopped and
ports 5069/5072 verified released. Existing `channel_services` edits were preserved.

## Administrator access correction

The live default administrator has the legacy `ab_crm_core.group_service` flag,
without messaging-service membership or mapped gateway accounts. Version
`19.0.1.0.1` now follows Sales Chatter's existing administrator exception while
continuing to reject messaging-service accounts and non-administrator service
accounts. All 10 backend tests pass in `crm_dashboard_clean_20261202` (log:
`/tmp/crm-dashboard-admin-fix-tests.log`). The live module upgrade succeeded and
fresh-process overview/detail reads passed as the affected default administrator.
The existing PyCharm process uses `--dev=xml`; activation of changed Python code
requires restarting that process.

Activation confirmed after the PyCharm restart: process 1918058 served the live
`get_overview` request at 2026-12-02 12:16:11 UTC with normal data queries and
without the earlier authorization warning. No user/group memberships were changed.
