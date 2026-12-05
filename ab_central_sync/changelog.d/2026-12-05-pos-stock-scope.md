ec2ff6785 | emadco88 | 2026-12-05 | ab_central_sync/ Scope inventory by replica and writer stores with explicit totals-only access

Current changes before commit:
- Resolve POS stock detail permissions from the authenticated writer's matched replica without requiring a personal inventory store or designated purchase assignment.

Files changed:
- ab_central_sync/models/enrollment.py
- ab_central_sync/models/gateway_policy.py
- ab_central_sync/controllers/gateway.py
- ab_central_sync/API_SETUP.md
- ab_central_sync/guide.md
- ab_central_sync/workflow.md
- ab_central_sync/changelog.d/2026-12-05-pos-stock-scope.md
