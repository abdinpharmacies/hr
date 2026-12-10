9129ab62 | emadco88 | 2026-12-10 | ab_store/ UPD allow 8+ password and allow id<=6

- Allowed 8–256 character Branch passwords and removed the numeric user-ID restriction.

b5e3c699 | emadco88 | 2026-12-10 | ab_store/models/ab_user_replica_access.py UPD allow to change admin pass

- Included active internal Settings administrators as password targets; kept delivery accounts excluded.

16ee0714 | emadco88 | 2026-12-10 | ab_store/ UPD reset_password = True after submit

- Kept password reset enabled after submission.

Current changes before commit:

- Use one model and one editable Password field. Save keeps an admin-only plaintext draft; Submit stores Fernet ciphertext, with no draft delivered to a Branch.
- Remove the old Submit wizard and keep Reset Password persistent after Submit, including when explicitly unchecked.
- Advance the Central user's UTC write date on Submit without changing their Central login password. Publish a separate user revision for newer Branch clients and retain the one-reset behavior for old clients.

Files changed:

- ab_store/__manifest__.py
- ab_store/changelog.d/2026-12-10-replica-user-access.md
- ab_store/i18n/ar.po
- ab_store/i18n/ar_001.po
- ab_store/models/__init__.py
- ab_store/models/ab_user_replica_access.py
- ab_store/models/ab_user_replica_access_submit.py (removed)
- ab_store/security/ir.model.access.csv
- ab_store/static/src/js/replica_password_field.js
- ab_store/static/src/xml/replica_password_field.xml
- ab_store/views/replica_user_access_views.xml
