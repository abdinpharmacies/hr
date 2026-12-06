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

Active internal CRM Staff, CRM managers and administrators can view the dashboard.
Messaging service accounts, non-administrator CRM service accounts and public/portal
users are rejected on both public RPCs. System administrators retain access when
they carry only the legacy CRM service flag, matching Sales Chatter.
Existing model ACLs and record rules apply to counts, choices and rows. Health
results are read from a restricted cache only after scoping accounts to the
current company and permitted branches/channels. Connection credentials and
raw diagnostic responses are never returned to the browser.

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
environment through the normal deployment process. Version 19.0.1.1.0 adds the
15-minute `CRM channel connection checks` scheduled action. Odoo cron workers
must be running for scheduled checks. The implementation task does not install
into the live callcenter DB.

## Channel connection health

Overview displays one card per messaging account in the selected company,
branch and channel scope, independent of the activity date range. Cards show
connection, sending, receiving, queued/in-progress operations and last-check time.
The existing one-minute visible-page refresh reads cached health; the scheduled
action performs authenticated diagnostics every 15 minutes even when the page
is closed. CRM managers and administrators can run **Test connections** immediately.
Ordinary CRM Staff can view results but cannot trigger diagnostic requests.

Configure each account's existing administrator-only **Service URL** and
**Connection Key** for its gateway `/diagnostics` endpoint. Checks use configured
URLs only, no redirects or proxy environment, bounded response sizes/timeouts,
and no test customer messages. Missing settings show **Not configured**. Results
older than 20 minutes show **Stale result / Not verified**, rather than old online
status. Disabled Odoo accounts/channels and sending flags override readiness.

Deploy the updated `crm_messaging_gateway/app/health.py` and `app/main.py` through
the channel runtime release workflow as well as upgrading this Odoo addon.
The gateway's additive `capabilities` diagnostics report effective sending flags
and reception mode, including Website exchange reception. Older gateway versions
remain compatible; unreported send/exchange capabilities show **Not verified**.
No existing account identity response format is changed.

**Online** verifies the protected endpoint and account identity. **Ready** checks
worker health and enablement; Telegram polling also requires a fresh heartbeat.
Receiving reports connection and receiver readiness independently of incoming
message/order backlog age. Outgoing operations waiting over 15 minutes still
produce **Needs attention** for Sending. Delivery outcomes remain in the existing
failed/uncertain delivery indicators. Readiness does not prove provider acceptance,
customer delivery, external webhook routing, or remote Website authentication.
Authentication/mapping/malformed diagnostic failures are **Needs attention**;
unreachable/unready services are **Offline**. Manual tests never retry queued
operations or alter account enablement.

Python regressions are in `tests/`; HOOT cases are in `static/tests/`. Run Odoo with
`--test-tags=/ab_crm_dashboard`; use `/web/tests?filter=ab_crm_dashboard` for HOOT.
The runtime package must omit both test directories, caches and the
`web.assets_unit_tests` manifest entry. Keep the tests in the development checkout.

English source strings and both `ar.po` and `ar_001.po` are provided. The addon
registers its translations with the web client. See [VALIDATION.md](VALIDATION.md)
for the isolated validation evidence and its limits.
