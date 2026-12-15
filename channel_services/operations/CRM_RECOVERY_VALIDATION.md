# CRM recovery local rehearsal — 2026-12-14

The worktree was `/opt/odoo19/worktrees/callcenter19` on branch `callcenter19`.
The source was the `20261213-013357F` pgBackRest full backup and its matching
`20261213T013356Z` filestore snapshot. The WhatsApp bridge addons were removed
from production at 2026-12-13 14:27 UTC, after this backup. The target was a
consistent read-only `pg_dump` of current `crm19`, restored as
`crm_recovery_current` in a private local PostgreSQL 16 cluster. HTTP and cron
were disabled. No production database, service, or module was changed.

With the explicit `carrot` authorization, `ab_crm_whatsapp` and
`ab_crm_whatsapp_workspace` were installed only on the target clone. A temporary
security XML repair in `/tmp/crm-recovery/security/` activated the Telegram and
WhatsApp service users and granted the Website service user
`ab_crm_messaging.group_service`. All three mapped users were active and in that
group before the merge. The live service configs matched the archived account
codes, provider identities, and diagnostic keys without printing credentials.

The dry run passed, and the ORM merge committed in one transaction. It
preserved three current channels and created three disabled account mappings,
158 conversations, 225 messages, 221 incoming events, four outgoing operations,
155 Website customers, 146 Website orders, 21 Website sessions, 148 Website
events, 130 Website chat events, 44 saved replies, three read positions, and 186
Website read preferences. Two contacts, two phone records, four WhatsApp history
records, two WhatsApp profiles, four WhatsApp templates, and one message-media
record were also recovered. The media size and digest matched the source.

The matching filestore archive passed its SHA-256 manifest check and contained
814 files. The utility verified all 842 filestore-backed attachment references
through Odoo; no CRM-owned attachment row needed copying. The rebuilt chatter
index contained 172 summaries. All three recovered accounts had receiving and
sending disabled and connection state `untested`. Two temporary staff sessions
used for read-position validation were closed before commit.

A second apply created no records and left 1,459 recovery XML IDs, 172 chatter
change rows, and the total chatter revision count of 172 unchanged. A disposable
target copy with a changed provider account identity was rejected by the dry
run; that copy was removed afterward. A final read-only production check still
showed zero accounts, conversations, and messages, with both WhatsApp bridge
addons uninstalled. Production rollout and channel activation followed as a
separate phase.

## Production rollout — 2026-12-14

The separately authorized rollout targeted the existing `crm19` VPS. Before any
production change, the verified backup job produced snapshot
`20261214T084016Z` with pgBackRest label
`20261213-013357F_20261214-084017D`. The production CRM addon manifests
matched the code used in the local rehearsal. Both WhatsApp bridge addons were
installed using a temporary Odoo process on ports 5069 and 5072. An XML repair
activated the Telegram and WhatsApp service users and granted the Website
service user the messaging service group; all three passed the group check.

The historical source dump matched its SHA-256 checksum and was restored with
its 814-file filestore into a separate temporary source. The production dry run
matched the local inventory and verified 842 attachment references. The ORM
merge created three disabled accounts, 158 conversations, 225 messages, 221
messaging events, four outgoing operations, 155 Website customers, 146 orders,
21 sessions, 148 Website events, 130 chat events, 44 saved replies, and the
other records listed above. A second apply created no records. Odoo's
authenticated connection action marked each account ready, then Telegram,
WhatsApp, and Website reception and sending were enabled one at a time.

The Website service initially held 27 historical incoming events in review and
one pending event. A consistent queue copy was taken. One chat replay was
rejected because its order was absent; 23 reviewed order events were replayed
with their original identities and accepted. Ledger comparison then found ten
order events marked done in the queue but missing from Odoo after the uninstall.
Each was a first revision for a missing order; replaying the same identities
restored all ten. The remaining chat and livechat events were then accepted.
The final Website queue contained 322 done incoming events, zero pending or
review events, and every queued Website order and chat event ID was present in
the corresponding Odoo ledger.

Final authenticated diagnostics showed healthy loops and zero pending or
outgoing-review items for all three services. All three Odoo accounts were
enabled for reception and sending with connection state `ready`; the Odoo and
channel services were active. The WhatsApp webhook had no recent inbound event,
and the user chose diagnostics-only validation, so no live test messages were
sent. The temporary source database and staging files were removed, and the
local rehearsal database was stopped. The verified post-change snapshot is
`20261214T091202Z`, pgBackRest label
`20261213-013357F_20261214-091203D`, with 815 attachment files.
