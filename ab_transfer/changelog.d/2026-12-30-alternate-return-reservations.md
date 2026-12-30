# Return alternate reserved batches

Commit: `a0d9b9d61bf7542257f845879926c1d1d99dc6d3`  
Author: demo-erp19  
Date: 2026-12-24  
Subject: `ab_transfer/FIX: return validated purchase notice lines`

- Kept stock posting limited to the validated lines of a purchase notice.

Files changed: `models/reservation.py`, `changelog.d/2026-12-23-partial-notice-reservations.md`.

## Current changes before commit:

- Accept credit notices for alternate reserved batches after purchase-notice validation. The return consumes Pending Main stock from the actual batch and return store.
- Use the purchase notice's batch availability so selection and posting use the same stock stage.

Files changed:
- `models/reservation.py`
- `changelog.d/2026-12-30-alternate-return-reservations.md`
