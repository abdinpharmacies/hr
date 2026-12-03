e6bc7c50 | Hossam Elsheikh | 2026-12-02 | ab_sales/some edits in purchase

- Updated the permission label used for branch shortage confirmation.

Current changes before commit:

- Let the branch POS verify confirmation through the original invoice token and return the outcome through the existing submission flow.
- Use the effective submission status and message when reconciling protected drafts.

Files changed:

- ab_sales/models/ab_sales_pos_draft_slots.py
- ab_sales/static/src/pos/pos_action.js
- ab_sales/changelog.d/2026-12-03-submit-confirmation.md
