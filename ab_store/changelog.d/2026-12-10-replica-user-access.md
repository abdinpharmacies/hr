2f1e7345 | emadco88 | 2026-12-06 | ab_store: label the external store reference

- Clarified the external store reference label.

Current changes before commit:

- Let Settings administrators save a draft and submit a Branch-only password without a delivery deadline. The admin form shows only ciphertext; only global submissions can be delivered.
- Enforce one active issuance per user in Python. Submitting with Reset Password enabled publishes one reset per Branch and clears the checkbox. Previous records are not automatically queued.
- Enter and resubmit a replacement password inline on the same record. Plaintext is masked and kept out of ordinary form saves; Reset Password remains editable.
- Allow the existing authorized replication bearer to retrieve all-branches issuances without a replica proof. Central login credentials are not read.

Files changed:

- ab_store/__manifest__.py
- ab_store/changelog.d/2026-12-10-replica-user-access.md
- ab_store/i18n/ar.po
- ab_store/i18n/ar_001.po
- ab_store/models/__init__.py
- ab_store/models/ab_user_replica_access.py
- ab_store/models/ab_user_replica_access_submit.py
- ab_store/security/ir.model.access.csv
- ab_store/security/replica_access_groups.xml
- ab_store/static/src/js/replica_password_field.js
- ab_store/static/src/scss/replica_password_field.scss
- ab_store/static/src/xml/replica_password_field.xml
- ab_store/views/replica_user_access_views.xml
