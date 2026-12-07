# Shared CRM workspace transition

## Local source status, 2026-12-07

Implemented on local `callcenter19`, version `19.0.2.0.0` across CRM addons.
The local `callcenter` database has been migrated and the installed CRM addons
upgraded after explicit user authorization to pause the local server. The process
was already stopped when the pause was attempted. It remains stopped for the user
to restart in PyCharm on port 4092. Production has not been accessed or updated.

CRM customers, identities, conversations, messages, website orders, accounts and
channels no longer have active company/CRM-branch ownership fields. Historical
columns and branch records remain. The branch menu is explicitly inactive and
obsolete installed ownership rules are disabled. Public branch-directory records
retain addresses, coordinates and native store references.

Routing uses account → source channel → conversation/website target. Service users
are bound to their configured accounts, while CRM staff see shared customer data.
Manager configuration, protected audits, employee/browser sessions, private media,
read/ack state and native sales/store permissions remain enforced. Native company
context is retained only in transient permission caches that return permitted
sales stores; it does not partition CRM visibility. No invoice integration or
automatic customer linking was added. Manual catalog selection remains the user's
existing uncommitted local feature, adapted to shared CRM records.

Each channel has an explicit phone country. Settings / CRM provides the standalone
contact country. Migration flags conflicting historical or configured defaults
rather than guessing. Legacy branch arguments at bounded compatibility entrypoints
are ignored, and first-party clients no longer send them.

Browser drafts use employee keys; legacy company/employee keys merge without
losing conflicting text, attachments or original variants. Current clients persist
those drafts in IndexedDB per Odoo user/browser tab and restore only after employee
authentication. Old clients had memory-only drafts, so their unsent content must be
saved/exported before the first full refresh. See the [migration procedure](../../tools/crm_shared_workspace/README.md).

## Verified locally

- Rehearsed preparation, targeted upgrades and finalization on isolated database
  `crm_shared_workspace_validation_20261207`, copied from an existing local test
  database, not production. Gateway fresh installation also passed.
- 50 Odoo regression tests passed with zero failures/errors. Coverage includes
  staff/manager/service access, employee/browser session isolation, company-neutral
  CRM visibility, native store denial, catalog selection and lock contention,
  standalone contacts, phone normalization, branch-directory snapshots, account
  routing, Telegram/WhatsApp/website ingestion and replay, website reply queuing,
  cross-account refusal, dashboard queries and external order-link behavior.
- Nine preflight unit tests passed; seven Node tests passed across draft migration,
  manual selection, notification acknowledgement and dashboard request handling.
- Preparation and finalization reruns are safe; conflicting configuration keys
  were refused in a rollback-only database check.
- Compared all 34 existing CRM tables with the original snapshot: identical IDs,
  record counts, routing/evidence, historical ownership values, read state and
  audits. Permitted changes are closed session states, recomputed customer group keys,
  derived index revisions and their write metadata. Read/acknowledgement records
  and protected audits are preserved.
- English chatter and Arabic chatter/dashboard loaded in the browser. Arabic RTL
  layouts had no horizontal overflow at 360px and 1440px; filters expose source
  channels without CRM branch/company selectors. Real IndexedDB save/load restored
  draft text and attachment bytes while preserving employee separation.
- Python/XML/JavaScript syntax and all CRM Arabic PO catalogs passed validation.
  The clone has pre-existing missing filestore images; related warnings remain
  separate from passing workflow tests. Temporary test server was stopped.

Private logs are under `/tmp/crm_shared_*`; no reports containing record data or
credentials are committed. Development Odoo tests remain in ignored local test
folders and are excluded from runtime packaging. Source changes remain uncommitted.

## Local runtime and production boundaries

Latest read-only `callcenter` preflight found five CRM customers, including the two
previously unlinked records, with no collision/routing/country blockers. No cleanup
or native customer, sale, invoice, accounting or inventory mutation was performed.
The user permits disposable development data only in the CRM customer scope; the
migration preserves those records and does not require deletion.

The authorized local preparation, coordinated targeted upgrades and finalization
are complete. All 88 CRM/native table fingerprints match the pre-upgrade baseline
after excluding the documented derived fields and session closure; no unexpected
record or evidence changes were found. All five CRM customers and the two unlinked
records remain. Database and filestore recovery copies are in private directory
`/tmp/crm-callcenter-before-shared-20261207/`. The user can restart PyCharm and sign
in to CRM again. Ports 5069/5072 are released; no agent server remains.

Production planning begins only after user confirmation. A production-copy
rehearsal, complete backup/queue buffering, provider transport/edit/retry/concurrency
acceptance and separately authorized maintenance remain deployment prerequisites.
No live provider calls or production branch/invoice APIs were used in local checks.
The existing schema atlas remains a historical inventory, not a production release
claim.

## Subsequent local UI and sales-entrypoint cleanup

At the user’s request, workspace `19.0.2.0.5` removes the redundant top header and
moves employee identity/sign-out beside Inbox. Create order and Invoices client
navigation and CRM-to-POS handoff endpoints are removed; installed CRM menu/action
XML IDs are deleted explicitly during upgrade. The handoff model retains only its
historical fields and read-only guards so website references and existing rows
survive. Native invoice actions remain available in Sales, with no native module
changes. No replacement order/invoice flow or chatter-panel additions were added.

The compact Inbox/backend cleanup was applied to local `callcenter` after a fresh
backup at `/tmp/crm-callcenter-before-compact-20261207/`. All 88 CRM/native table
fingerprints were preserved. Fifty isolated Odoo regressions passed, as did
English/Arabic browser layout checks and icon sign-out. Generated LTR/RTL assets
are rebuilt. The local process is left stopped for a PyCharm restart; production
remains untouched.

### Mobile follow-up (19.0.2.0.6)

The user additionally requested responsive mobile optimization. Below 768px the
Inbox and conversation use separate views, with draft-preserving Back to Inbox
navigation. Desktop stays side by side. Touch targets, long names, message width,
16px inputs, safe-area padding and visual-viewport height are handled in the
workspace UI. English/Arabic browser checks passed at 360×800, reduced 320×480,
and desktop 1440×1000; mobile composer stayed within the viewport. Physical-device
keyboard testing is not claimed. Local upgrade and LTR/RTL asset rebuild completed;
production remains untouched and callcenter is stopped for the PyCharm restart.
