# 19.0.1.1.1 — Separate receiving readiness from incoming backlog

Developer: Alhassan Hossny

Previous relevant commit: 5672b6f8 | Alhassan Hossny | 2026-12-06 | ab_crm_dashboard/FEAT: monitor channel health every fifteen minutes

Current changes before commit:

- Remove the incoming backlog-age override from Receiving status. Queued orders/messages no longer turn a healthy receiver into Needs attention.
- Retain authenticated service/account checks, worker health, reception enablement, supported reception modes, polling heartbeat and stale-result handling.
- Leave Sending and failed/uncertain delivery metrics unchanged; existing metrics track outgoing delivery operations, not the gateway incoming review queue.
- Increment the addon patch version and document the Receiving status definition. No source UI strings or translations changed.

Validation:

- Targeted isolated local upgrade and 16 dashboard tests passed with zero failures/errors.
- Regression assertions cover a three-day incoming backlog with a ready receiver, unhealthy worker and disabled reception.
- Log: `/tmp/crm-receiving-health-tests.log`. The validation clone still reports its pre-existing missing attachment file; no test failures resulted.
- Whitespace checks passed. No production modifications, commits or pushes.

Files changed:
- `ab_crm_dashboard/models/channel_health.py`
- `ab_crm_dashboard/tests/test_dashboard.py`
- `ab_crm_dashboard/__manifest__.py`
- `ab_crm_dashboard/README.md`
- `ab_crm_dashboard/changelog.d/2026-12-06-receiving-connection-health.md`
