# 19.0.2.0.8 — Content-sized actions and mobile channel placement

- Fit the actions menu to its longest text label within the panel width on every screen size.
- Remove the Sign out icon while retaining its red hover/focus background.
- Place mobile channel navigation between Back and the customer name/phone in one row, with bounded scrolling for multiple channels.
- Files changed: static/src/workspace.scss, static/src/workspace.xml, __manifest__.py, README.md.
- Validation: XML parsing, frontend regressions, LTR/RTL asset compilation, desktop/tablet/mobile menu sizing, and 320px LTR/RTL website header checks passed.
