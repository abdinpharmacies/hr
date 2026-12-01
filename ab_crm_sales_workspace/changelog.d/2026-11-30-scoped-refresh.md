Current changes before commit:

- Classify delivery-state/reference writes as status invalidations, preserving message-content invalidations and employee/company scoping.
- Refresh the selected thread only for matching conversation invalidations. Status-only updates refresh message delivery indicators without reloading inbox, contact directory or unread notifications; mixed changes and periodic/reconnect recovery retain full refresh behavior.
- Avoid queuing an additional periodic full notification poll while a poll is already active. Explicit invalidations retain their scoped/full recovery behavior, and idle periodic polling keeps the same five-second interval.
- Reproduce unnecessary request fan-out and periodic full-poll promotion with source-level JavaScript regressions before correction, and retain server regressions for metadata categories, private coalescing, revocation and employee-scoped reads.
- Use shared account eligibility guards for staff decisions and location-send authorization, retaining exclusive conversation locking and account-setting update conflicts. Forward the private lock selection through the workspace service-account mapping check.
- Use the native bus connection state to avoid full fallback scans while a live workspace is focused. Keep the same five-second selected-thread and employee-session checks, full disconnected/failed-transport/outside-workspace polling, reconnect reconciliation and full reconciliation after an active-scope denial. Preserve all invalidation subscriptions.
- Reproduce connected fallback duplication before correction and verify live/disconnected behavior, cached-session restoration, scope denial, reconnection and employee-session expiry with source-level regressions.
- Increment the patch version to 19.0.1.44.6. No new UI strings, schema, authorization, lease, retry budget or acceptance deadline changes.

Files changed:
- __manifest__.py
- models/invalidation.py
- models/workspace.py
- models/branch_location.py
- static/src/workspace.js
- static/src/session_service.js
- static/src/feedback.js
- tests/test_workspace.py
- changelog.d/2026-11-30-scoped-refresh.md
