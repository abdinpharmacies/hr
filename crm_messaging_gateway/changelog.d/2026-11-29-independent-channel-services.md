Current changes before commit:

- Build versioned SQLite-only transport and fastwhatsapp, fastelegram, fastecommerce wheels from the maintained gateway implementation.
- Lazy-load the legacy PostgreSQL implementation so SQLite-only releases have no PostgreSQL driver dependency.
- Enforce channel-scoped configuration with local provider credentials and immutable account registry bindings.
- Partition verified queue exports using explicit account, authentication-source and polling identities; retain linked audits, receipts, fingerprints and ambiguous outcomes.
- Add private authenticated diagnostics, channel monitoring, online backup schedules and hardened deployment templates.
- Preserve existing ecommerce v1-v4, authentication, messaging and provider exchange behavior.

Validation and activation:

- See channel_services/VALIDATION.md and channel_services/README.md.
- No deployed service, production database, provider callback or domain is changed by building the releases.
