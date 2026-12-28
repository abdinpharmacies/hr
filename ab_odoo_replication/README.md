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

## Full downloads and backfills

The standard replication order downloads stores, replica assignments, then cashier accounts. A download of `ab_replica_db` always refreshes the Central catalog, including `allowed_sales_store_ids`, so an older assignment cannot be skipped by a newer checkpoint. This uses the existing source user's read access.

For another installed model, `replicate_model(model_name, replicate_all=True)` downloads the complete catalog visible to the configured source user, including archived records. To backfill particular records without changing the model's normal checkpoint, also give an explicit domain, for example `extra_domain=[('id', '=', record_id)]`. Standard model and field access still applies.

## Optional Branch-only passwords

On Central, go to **Settings → Users & Companies → Replica User Access**. Save a Branch-only password draft in the **Password** field and then click **Submit** to encrypt and publish it. Unsubmitted drafts are stored as plaintext on Central and available to Settings administrators; do not log or expose database backups containing them. A draft is never sent to Branch and does not replace the currently submitted credential. Leave the replica selection empty for all branches.

**Reset Password** is a persistent setting. With it enabled, a Branch verifies the submitted password against its local hash after each newer Central user update. If the local password differs, it applies the submitted password through Odoo's setter. With **Reset Password** off, Branch leaves the password alone. Submit advances Central's user `write_date` in UTC without changing the Central login password. For built-in and administrator accounts, Branch can only reset an existing active internal account with a matching ID and login; ordinary built-in user replication is unchanged.

Branch uses its existing API key over HTTPS. After normal `res.users` replication it checks submission and user timestamps separately, so a failed password check remains retryable even if the master-data checkpoint moved. No Central login credential or decryption key is delivered. Receipts under `ab_odoo_replication.replica_access.*` record the latest submission and user revision, including matches that needed no change. An existing receipt starts tracking user revisions without replaying the already-applied submission during upgrade.
