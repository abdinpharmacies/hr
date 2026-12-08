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
not read privileged Nginx files, execute service commands, enable protection, or
verify that a client is human. The journal is not an automatic collector of all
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
