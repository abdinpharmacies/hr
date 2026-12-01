# Website Sales Chatter 19.0.1.18.9

Website intake used an exclusive branch lock that also conflicted with unrelated
messages inserting a foreign-key reference to that branch. Loaded staging showed
website 409 responses and cross-channel serialization failures at message inserts.

Intake now uses Odoo's `allow_referencing=True` lock mode. It still serializes
intake and branch changes, preserves the existing branch snapshot fence and all
account eligibility checks, and permits foreign-key references without changing
branch identifiers. Busy branch guards enter the existing transaction retry path.
The retry budget, queue ordering, deduplication and activation controls are unchanged.

A disposable PostgreSQL probe verifies that references succeed while competing
intake, metadata updates and deletion remain blocked. The Odoo concurrency probe
also checks an actual staff reply and competing intake/branch update. Full-source
correctness and performance acceptance remain required. No source UI strings changed.
