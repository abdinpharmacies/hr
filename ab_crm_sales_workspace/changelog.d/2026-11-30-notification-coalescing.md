Current changes before commit:

- Coalesce bus-triggered unread notification polling into one scheduled refresh per second, retaining the union of affected conversation IDs and full reconciliation on overflow/reconnect.
- Keep active-thread invalidation delivery on the existing 75 ms path, direct read acknowledgement and the five-second fallback unchanged.
- Cancel queued notification work when changing employee session or clearing the session. Server-side permission checks and request-generation fencing remain unchanged.
- Increment the patch version to 19.0.1.44.8. No UI strings or database schema change; both Arabic catalogs remain unchanged.
- This is a bounded correction following PostgreSQL staging measurements showing notification polling among the dominant request costs. Performance acceptance requires new-source validation.

Files changed:
- __manifest__.py
- static/src/session_service.js
- changelog.d/2026-11-30-notification-coalescing.md
