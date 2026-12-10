# Direct Branch replication (Odoo 19 JSON-2)

Configure these **Branch** System Parameters for scheduled model downloads and the passive user report:

| Key | Value |
| --- | --- |
| `ab_odoo_replication.central_url` | HTTPS base URL of the existing authoritative Odoo replication source |
| `ab_odoo_replication.central_db` | Database name on that source |
| `ab_odoo_replication.central_api_key` | API key of a source user authorized to read the required records, relations and fields |

Set `decryption_key` in the Branch Odoo server configuration. Save `ab_odoo_replication.central_api_key`, then select its parameter record and choose **Action → Encrypt Parameter Value**. The connection requires `fernet:` ciphertext and reads only its own parameters. You can enter the same API key as Sales if the Central user is authorized for both flows; neither connector borrows a key from the other. Repeat the action after replacing the key. A valid prefixed value is validated without writing or re-encrypting it. Invalid ciphertext aborts the selection without partially encrypting other rows.

The encryption action is administrator-only and can be used on **any** selected nonempty parameter value. It encrypts the value, not its name. Select only parameters whose consumers decrypt Fernet values: for example, `ab_odoo_replication.central_url` and `ab_odoo_replication.central_db` must remain readable. This addon does not auto-encrypt on save or change the behavior of other installed addons.

Run the existing scheduled replication groups intended for the store. Direct downloads use the source user's Odoo ACLs/record rules, not the Central gateway's model-policy list. The source needs standard `/json/2` access, including `ir.model.data` read access when replicating user group mappings. The existing model mapping, `extra_fields`, archived-record handling and per-model checkpoints still apply. User identities and allowed group mappings can be copied, not source login passwords or password hashes.

Before enabling jobs on an existing Branch, verify that `ab_odoo_replication.central_url` and `ab_odoo_replication.central_db` identify the **same authoritative dataset** as its existing record IDs and replication cursors. Do not reuse cursors/force-ID mappings from a different database. Restrict source access to the records the branch should receive. Keep `ab_sales.central_*`, `server_gateway`, and `database.uuid` independent of replication setup; `server_user` and `server_password` are not read or deleted by this addon.

## Optional Branch-only passwords

On Central, **Settings → Users & Companies → Replica User Access** lets Settings administrators save a record and then click **Submit** to provide a Branch-only password. Central encrypts the password on submit using its configured `decryption_key` and stores only `fernet:` ciphertext. Saving the record alone doesn't trigger a reset. Check **Reset Password** before submitting to publish one reset per participating Branch. Submit clears the checkbox; a later submit with it unchecked cancels any pending reset and does not change Branch passwords.

Branch uses its existing `ab_odoo_replication.central_api_key` over HTTPS. No separate key, proof, serial header, Branch dependency, or change to cron `42` is required. Branch can fetch only active, submitted records with **no replica selection**. There is no delivery deadline. Central sends the submitted Branch-only password over HTTPS, not Central login credentials or Central's decryption key. Existing records aren't queued by the upgrade; submit them explicitly.

After an unscoped, committing `res.users` import, Branch checks the user ID and login. It verifies the submitted password against its local hash: a match is recorded without rewriting the password, and a mismatch is applied through Odoo's password setter. No `write_date` change is needed to signal a submission. Missing features, missing requests, and delivery errors leave current passwords unchanged. Built-in, inactive, external, and Settings administrator accounts aren't provisioned.

The receipt under `ab_odoo_replication.replica_access.*` records the latest issuance and submission processed for that user. Keep receipts intact when retrying and in Branch database backups. A later local password change is not reverted unless an administrator submits another reset.
