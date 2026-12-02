Current changes before commit:

- Store transfer requests, shipments and receipt history on central. Authenticate branch operations and post each batch movement once through the locked native ledger.
- Return up to 40 catalog products for the transfer picker and use the product catalog's name, code and barcode lookup for typed searches.

- Offer newly activated transfer partners after their branch has acknowledged its opening stock.

Files changed:

- ab_central_transfer/__init__.py
- ab_central_transfer/__manifest__.py
- ab_central_transfer/controllers/__init__.py
- ab_central_transfer/controllers/transfer.py
- ab_central_transfer/i18n/ar.po
- ab_central_transfer/i18n/ar_001.po
- ab_central_transfer/models/__init__.py
- ab_central_transfer/models/transfer.py
- ab_central_transfer/security/groups.xml
- ab_central_transfer/security/ir.model.access.csv
- ab_central_transfer/views/replica.xml
- ab_central_transfer/changelog.d
