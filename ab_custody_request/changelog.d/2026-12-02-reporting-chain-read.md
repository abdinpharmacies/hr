Commit: `ad53b7573`
Author: erp19
Date: 2026-11-30
Original commit subject: `ab_custody_request/ FIX security for accountant to read all custody headers`

- Granted accountants read-only access to custody request headers.

Files changed:
- `security/ir.model.access.csv`
- `security/record_rules_ab_custody_request_header.xml`
- `changelog.d/2026-11-30-accountant-header-read.md`

Current changes before commit:
- Let custody users at any level in an employee's HR reporting chain open submitted requests and their detail lines without granting access to other employees' requests or extending draft visibility.
- Let the direct manager or the direct manager's manager approve and forward to Accounting. Higher-level managers stay read-only, and only the direct manager can return a request to draft.
- Check the approval window against the actual approver and record who approved in the request's chatter. Viewing a request still grants no edit or standalone notification access.

Files changed:
- `models/ab_custody_request_header.py`
- `security/record_rules_ab_custody_request_header.xml`
- `security/record_rules_ab_custody_request_line.xml`
- `views/ab_custody_request_header.xml`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `changelog.d/2026-12-02-reporting-chain-read.md`
