43af8349 | emadco88 | 2026-11-09 | migrate19 INIT

- Introduced product sources on the migration branch.

e836d962 | Hossam Elsheikh | 2026-12-01 | ab_product_source: Recompute unit cost when price, discount or tax changes

- Updated purchase cost calculations.

Files changed:

- ab_product_source/models/ab_product_source.py

Current changes before commit:

- Record the document unit label and conversion on each batch. Use the recorded factors for historical quantities, prices and costs.

Files changed:

- ab_product_source/i18n/ar.po
- ab_product_source/i18n/ar_001.po
- ab_product_source/models/ab_product_source.py
- ab_product_source/views/ab_product_source.xml
