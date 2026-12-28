# Order notification cards and sound

## Current changes before commit:

- Remove the manual Test order sound action from the employee overview and top bar; show a non-interactive sound-enabled status instead.
- Activate browser audio silently and retain automatic sounds for new assigned orders, explicit mute controls and active-tab ownership.
- Preserve existing translation entries and add the replacement status in both Arabic catalogs.

Files changed:

- `ab_ecommerce_storefront/changelog.d/2026-12-28-order-notifications.md`
- `ab_ecommerce_storefront/static/src/js/order_notifications.js`
- `ab_ecommerce_storefront/static/src/xml/order_notifications.xml`
- `ab_ecommerce_storefront/static/src/scss/order_notifications.scss`
- `ab_ecommerce_storefront/i18n/ab_ecommerce_storefront.pot`
- `ab_ecommerce_storefront/i18n/ar.po`
- `ab_ecommerce_storefront/i18n/ar_001.po`

## Recent commit

Commit: `28b262e9`
Author: Mohamed Fawzy
Date: 2026-12-28
Original subject: `ab_ecommerce_storefront/FIX: activate order sound on the employee overview`

- Add visible Enable order sound and Test order sound controls directly to Order Overview, with a separate mute button. Testing sound always plays a preview and never toggles audio off.
- Route order sounds to the employee tab where audio was enabled or last used, even when another Odoo tab owns the background bus connection; retain cross-tab and burst suppression.
- Translate the controls into both Arabic catalogs and preserve ordinary order visibility and recipient checks.
- Pass 24 UI checks, including a non-primary activated tab receiving audio and repeated preview clicks retaining sound.

Files changed:

- `ab_ecommerce_storefront/changelog.d/2026-12-28-order-notifications.md`
- `ab_ecommerce_storefront/static/src/js/order_notifications.js`
- `ab_ecommerce_storefront/static/src/js/order_overview.js`
- `ab_ecommerce_storefront/static/src/scss/order_notifications.scss`
- `ab_ecommerce_storefront/static/src/scss/order_overview.scss`
- `ab_ecommerce_storefront/static/src/xml/order_notifications.xml`
- `ab_ecommerce_storefront/static/src/xml/order_overview.xml`
- `ab_ecommerce_storefront/i18n/ab_ecommerce_storefront.pot`
- `ab_ecommerce_storefront/i18n/ar.po`
- `ab_ecommerce_storefront/i18n/ar_001.po`

## Recent commit

Commit: `1155c25a`
Author: Mohamed Fawzy
Date: 2026-12-28
Original subject: `ab_ecommerce_storefront/IMP: add themed order alerts with notification sound`

- Replace native order popups with module-scoped cards matching the navy, blue and violet Order Overview theme, including IBM Plex Arabic, order references and an Open order action.
- Play the existing Odoo new-message alert through a module-owned audio controller. Add explicit enable/preview and mute controls; recover from blocked autoplay, retain user preferences and suppress duplicate sounds across tabs and notification bursts.
- Preserve recipient access checks, company isolation, persistent activities and once-only notification behavior. Send only the document model, identifier and tracking reference needed for navigation.
- Support English and both Arabic catalogs, keyboard dismissal, paused dismissal while reading or focusing controls, reduced motion and bounded responsive card stacks.
- Pass 21 isolated ORM tests and 20 headless UI checks, including actual audio decoding/playback after user activation and six responsive language/viewport combinations. Existing missing legacy-import tables remain a limitation of the isolated scratch database; no fresh full-system installation was tested.

Files changed:

- `ab_ecommerce_storefront/__manifest__.py`
- `ab_ecommerce_storefront/changelog.d/2026-12-28-order-notifications.md`
- `ab_ecommerce_storefront/i18n/ab_ecommerce_storefront.pot`
- `ab_ecommerce_storefront/i18n/ar.po`
- `ab_ecommerce_storefront/i18n/ar_001.po`
- `ab_ecommerce_storefront/models/call_center_assignment.py`
- `ab_ecommerce_storefront/static/src/js/order_notifications.js`
- `ab_ecommerce_storefront/static/src/scss/order_notifications.scss`
- `ab_ecommerce_storefront/static/src/xml/order_notifications.xml`

## Recent relevant commit

Commit: `ea7b942b`
Author: Mohamed Fawzy
Date: 2026-12-28
Original subject: `ab_ecommerce_storefront/IMP: rename customer service and order follow-up manager role`

- Rename the manager role and related English/Arabic messages while preserving role identity and permissions.

Files changed:

- `ab_ecommerce_storefront/changelog.d/current.md`
- `ab_ecommerce_storefront/i18n/ab_ecommerce_storefront.pot`
- `ab_ecommerce_storefront/i18n/ar.po`
- `ab_ecommerce_storefront/i18n/ar_001.po`
- `ab_ecommerce_storefront/models/call_center_assignment.py`
- `ab_ecommerce_storefront/models/staff_directory.py`
- `ab_ecommerce_storefront/security/security_groups.xml`
