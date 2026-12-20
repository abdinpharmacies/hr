Commit: addfd67d
Author: Hossam Elsheikh
Date: 2026-10-25
Original commit subject: ab_sales_channel/allow sales channel in callcenter submissions

- Allowed the POS submission to carry its selected Sales Channel into the local header.

Files changed:
- ab_sales_channel/changelog.d/2026-10-25-callcenter-pos-field-allowlists.md
- ab_sales_channel/models/__init__.py
- ab_sales_channel/models/ab_sales_pos_api.py

Current changes before commit:
- Require a readable, active Sales Channel before creating a new Call Center sale header.
- Preserve existing sales without a channel during retries.
- Translate the validation message in both Arabic catalogs.

Files changed:
- ab_sales_channel/models/ab_sales_pos_api.py
- ab_sales_channel/i18n/ar.po
- ab_sales_channel/i18n/ar_001.po
- ab_sales_channel/changelog.d/2026-12-20-local-sales-channel.md
