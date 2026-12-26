## Recent relevant commit

- Commit: `1a12b154`
- Author: demo-erp19
- Date: 2026-12-25
- Original subject: ab_transfer_requests: record the verified shipment request
- Keep the verified request reference on its shipment.

Files changed: `__manifest__.py`, `changelog.d/2026-12-25-branch-reporting-payload.md`, `models/request.py`.

## Current changes before commit:

- Sales Managers can open Transfers → Transfer Requests and read the request, its items, and any linked shipment. Access covers their allowed companies without creation, editing, deletion, or workflow rights.

Files changed: `__manifest__.py`, `changelog.d/2026-12-26-sales-manager-read-access.md`, `i18n/ar.po`, `i18n/ar_001.po`, `security/ir.model.access.csv`, `security/record_rules.xml`, `views/transfer_request_views.xml`.
