# Shared channel transport 1.1.1 — bounded worker scheduling

A slow empty operation could exhaust the scheduling quantum and tell the caller
to sleep before checking other pending work. Recovery could also consume the
entire quantum before any scheduled operation ran. Regressions reproduced both
conditions.

The worker now retains its empty-scan position across bounded cycles and requests
an idle wait only after a complete empty scan. Recovery remains before scheduling,
and each cycle runs at least one operation before yielding. The existing limit of
25 operations and 250 ms between operation boundaries remains. Queue ordering,
leases, recovery transitions, provider calls and transaction retries are unchanged.

All 21 scheduling tests pass, including the three previously failing regressions.
Adapters 1.0.1 pin shared transport 1.1.1. Full-source topology and performance
acceptance must be rerun; the earlier 1.1.0 results remain historical evidence.
