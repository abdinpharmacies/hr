# CRM / OMS Overview

Native OWL dashboard under **CRM / OMS → Overview**. Chatwoot is a UI/UX
reference only; this addon introduces no Vue, Tailwind, Chatwoot service or
Odoo core modification. Existing Sales Chatter remains the conversation workspace.

## Scope and metrics

The default range is seven calendar days including today, in the user's stored
timezone. Today, 30 days and custom ranges of up to 90 days are supported.
The active Odoo company and authorized branches bound every query. Archived
channels remain available so archiving does not remove historical activity.

- Active chats: distinct non-website conversations, website orders and Support
  sessions with incoming or outgoing messages during the range. Website targets
  remain separate even when they share a conversation.
- Incoming/outgoing: canonical message records by local ingestion date; staff
  notes and reaction events are excluded. Outgoing does not imply delivery.
- Website orders: order records by first local receipt (`create_date`), not events
  or revisions. Repeated updates do not increase the count.
- Failed/uncertain: current outgoing operations, independent of the date filter.
  The existing workspace status mapping is shared: cancelled counts as failed;
  review and resolved count as uncertain.

The activity chart groups by local calendar day and provider. Detail queries use
the same domains as totals. Details default to 25 rows and accept up to 100;
the opaque-to-the-client cursor is a bounded offset. Concurrent changes can
shift pages; the UI suppresses duplicate rows.

## Access and behavior

Active internal Sales Operations agents, CRM managers and administrators can
view the dashboard. Callcenter users also need an active linked employee.
Messaging service accounts, non-administrator CRM service accounts and public/portal
users are rejected on both public RPCs. System administrators retain access when
they carry only the legacy CRM service flag, matching Sales Chatter.
Existing model ACLs and record rules apply to counts, choices and rows. The only
elevated read checks whether the current callcenter user has an active employee;
it returns no employee data and does not expand reporting scope.

No employee PIN is required for reporting. Conversation links retain the existing
Sales Chatter employee/PIN flow. Website links carry the exact order/Support
target; messages without usable website target evidence are not linked to an
arbitrary chat. Reporting does not mark messages read, retry, send or modify orders.

Refresh runs manually and every 60 seconds while the page is visible. Requests
are serialized, outdated responses discarded and lifecycle listeners cleaned up.
Failures retain the last successful results and timestamp. The native Odoo dialog
provides the detail drawer's keyboard handling and focus restoration.

## Development and rollout

Install `ab_crm_dashboard` and upgrade `ab_crm_sales_workspace` in the intended
environment through the normal deployment process. No data migration or new cron
is needed. The implementation task does not install into the live callcenter DB.

Python regressions are in `tests/`; HOOT cases are in `static/tests/`. Run Odoo with
`--test-tags=/ab_crm_dashboard`; use `/web/tests?filter=ab_crm_dashboard` for HOOT.
The runtime package must omit both test directories, caches and the
`web.assets_unit_tests` manifest entry. Keep the tests in the development checkout.

English source strings and both `ar.po` and `ar_001.po` are provided. The addon
registers its translations with the web client. See [VALIDATION.md](VALIDATION.md)
for the isolated validation evidence and its limits.
