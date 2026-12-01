# 19.0.1.18.7 — Request-scoped website display names

The four-worker synthetic profile identified repeated website order/session
lookups while serializing inbox display destinations and customer names. Reuse
that computed display name only within the existing read-request cache, retaining
its user, company, record and full-context key. The next request resolves it again.

No identity, target selection, access rule, reply protocol or source UI string
changes. Existing Arabic catalogs remain applicable. Runtime acceptance remains
pending the unchanged correctness and performance gates.
