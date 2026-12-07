# Mobile Inbox and conversation layout

Baseline inspected: `c0ecba407776e95374b3e9b57fdb43dc891e6f67`, Alhassan Hossny,
2026-12-06, `ab_crm_sales_workspace/Perf : - Removed unused source, phone,
review/history fields, directory key, and custom import workflow.`

Current changes before commit:

- Replace the stacked mobile Inbox/chat layout with one visible panel below 768px.
  Conversation selection opens chat; Back to Inbox retains selection and unsent
  drafts. Notification/deep-link navigation still opens the requested conversation.
- Keep desktop side-by-side layout; add a mobile-only accessible back control,
  full-width messages, touch controls, readable inputs and safe-area spacing.
- Adapt available height to visual-viewport changes. Hide the mobile back button on
  desktop and mirror its arrow in RTL. Add both Arabic translations.
- Version `19.0.2.0.6`; no backend or customer-data changes in this mobile follow-up.

Validation:

- Browser verified Inbox/chat switching at 360×800, a reduced 320×480 viewport,
  Arabic RTL and English LTR, then desktop at 1440×1000. No horizontal overflow;
  composer remained within the viewport. At 360×800, messages occupied 584px.
- Real workspace/website-patch regression tests verify returning to Inbox and
  reopening the conversation preserves the unsent draft. Existing customer-dialog
  tests continue to pass. Translation and asset compilation checks passed.
- Tests simulate viewport resizing; no physical-device virtual keyboard test is
  claimed. Local server remains stopped for the user’s PyCharm restart.

Files changed:

- `__manifest__.py`
- `README.md`
- `static/src/workspace.js`
- `static/src/workspace.xml`
- `static/src/workspace.scss`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `changelog.d/2026-12-07-mobile-workspace.md`
