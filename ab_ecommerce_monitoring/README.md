# Ecommerce Monitoring

The administrator workspace at `/ab/monitoring/overview` combines current
application checks with an append-only operational journal. The Activity Log
tab supports text search, event-type filters, pagination and expandable details.
The latest recorded verification can include before/after page timings and a
bounded traffic observation. All labels support English and Arabic, including RTL.

Events are stored in `ab_ecommerce_monitoring_event`. System administrators can
read and create records for their allowed companies. Normal administrator access
cannot edit or delete an existing event, including through direct ORM/RPC calls.
Public, portal and other internal users have no event-model access; the page
also checks administrator access server-side and returns `Cache-Control: no-store`.
Event content is escaped and optional measurement values are normalized before
rendering. Company isolation applies to both the journal and saved measurements.

The page distinguishes request-time checks from historical evidence. It does
not execute service commands, enable protection, or verify that a client is human.
The journal is not an automatic collector of all
system logs. Administrators can add future operational notes through Manage
entries. Existing worker, queue and integration views remain available.

The December 2026 incident history is maintained outside the runtime addon in
`performance/crawler-guard/20261208/monitoring-events.json`. The adjacent
`import_monitoring_log.py` provides a bounded, privileged, one-time ORM import
for the intended website company. It is idempotent by company/event reference
and stores English and active Arabic translations. It is not a module hook,
migration or automatically installed incident dataset.

Validation fixtures and tests are retained outside the addon under
`performance/monitoring-ui-qa`. Production addon packaging contains no tests,
fixtures, demo records, generated caches or lifecycle hooks.

## Website requests

The optional Website requests tab at `/ab/monitoring/overview?section=requests`
captures one recent snapshot when opened in the foreground. Read a new snapshot
is the only way to fetch again. Search, time/result filters and 50-row pagination
operate entirely on that in-memory browser snapshot. Other monitoring tabs do
not load the reader JavaScript or request Nginx logs. Hidden tabs do not start a
read, and hiding/leaving the page aborts the browser request without resuming it
automatically. An already accepted server read can still finish within its bounds.

There is no polling, scheduled collector, cron, PostgreSQL request table, browser
storage or persisted snapshot. Existing Nginx logging and logrotate continue
independently of this UI. This addon neither changes retention nor promises a
seven-day search. Retention describes the lifetime of existing files, not seven
days of opening the page.

Each capture reads at most 1 MiB, parses the last 4,000 lines and returns up to
2,000 sanitized requests for `abdinpharmacies.com`. It reads the current
`/var/log/nginx/odoo.performance.log` first and uses any remaining budget for its
uncompressed `.1` predecessor. It never scans compressed archives or access/error
logs. Inode deduplication, fixed-size file snapshots and partial-line handling
accommodate rotation. The UI reports capture time, loaded range, reader duration
and truncation; counters and searches describe that sample only.

Only allowlisted request metadata is returned. Query strings, fragments, client
addresses, user-agent text, cookies and authorization headers are omitted. Paths
are capped at 256 UTF-8 bytes and rendered as text. Declared crawler categories
do not prove client identity. A response from upstream Odoo is not counted as an
Nginx denial merely because its status is 403 or 429.

The snapshot route requires an authenticated Settings administrator, the exact
configured database, the default website domain `abdinpharmacies.com`, and that
website's company in the caller's allowed companies. It uses no `sudo()`. The
endpoint rejects query parameters, arbitrary filenames and cross-company access.
Responses use `Cache-Control: no-store`. The route is disabled unless
`AB_MONITOR_LOG_DATABASE` matches the active database.

## Restricted reader setup

Deployment requires explicit host configuration; installing/upgrading the addon
does not install services or change filesystem permissions. The supplied files
under `security/systemd/` target the existing Abdin host paths and service users.
Review them against the intended host before installation:

1. Install `ab-monitor-log-reader.socket` and `ab-monitor-log-reader@.service` in
   `/etc/systemd/system/`, and install `odoo19-log-reader.conf` as
   `/etc/systemd/system/odoo19.service.d/log-reader.conf` for the `ecom19` database.
2. Confirm `www-data` can already read the two Nginx performance files. The helper
   uses that existing unprivileged owner; do not grant Odoo the `adm` group,
   passwordless shell commands or raw-log permissions.
   Install `services/log_reader.py` as the root-owned, mode-0644 file
   `/usr/local/lib/ab-monitor-log-reader/log_reader.py`, in a root-owned 0755
   directory. Refresh that installed copy when deploying reader changes. This
   lets the helper run without granting `www-data` traversal of the protected
   `/opt/odoo19` directory or letting Odoo replace the helper executable.
3. Reload systemd and enable/start only `ab-monitor-log-reader.socket`. Apply the
   Odoo environment drop-in during the authorized deployment restart.
4. Validate by opening Website requests as an allowed administrator. No separate
   background probe or log scan is needed.

The Unix socket is mode 0600, owned by `odoo19`. Socket activation starts one
short-lived Python process per accepted connection, with a maximum of two
concurrent instances. It accepts one fixed snapshot operation, reads once,
returns sanitized JSON and exits. The service has a read-only filesystem,
no network access, no capabilities, a 64 MiB memory limit and a four-second
runtime limit. Odoo's socket client has a two-second timeout. When the service is
unavailable the UI shows an error and waits for manual action; it never retries.

This uses systemd's documented [per-connection socket activation](https://www.freedesktop.org/software/systemd/man/latest/systemd.socket.html)
and [execution sandbox](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html).
Stopping/disabling the socket and removing the Odoo environment variable disables
access without altering existing Nginx logging or historical journal entries.
