Initial implementation (uncommitted) | hagerYasser | 2026-12-01 | Branch model gateway

Current changes before commit:

- Remove automatic per-request JSON file generation and the manual export action.
- Retain durable database payloads, offline delivery, status checks and duplicate protection.
- Preserve existing recovery files and all queued request data.

Files changed:

- ab_branch_gateway/models/gateway.py
- ab_branch_gateway/models/submission.py
- ab_branch_gateway/views/gateway.xml
- ab_branch_gateway/__manifest__.py
- ab_branch_gateway/README.md
