from odoo import _, fields, models
from odoo.exceptions import ValidationError


class WalletReplication(models.AbstractModel):
    _inherit = 'ab_odoo_replication'

    def _download_from_json2(self, model_name, limit, commit, extra_fields, replicate_all, extra_domain):
        # Installed noupdate cron records may still name the former master.
        if model_name == 'ab_wallet':
            model_name = 'ab_sales_cashier_account'
        if model_name != 'ab_sales_cashier_account':
            return super()._download_from_json2(model_name, limit, commit, extra_fields, replicate_all, extra_domain)

        stores = self.env['ab_sales_inventory']._offline_replica().allowed_sales_store_ids
        if not stores:
            raise ValidationError(_('Store is not enrolled for this branch.'))
        scope = fields.Domain('store_ids', '=', False) | fields.Domain('store_ids.code', 'in', stores.mapped('code'))
        # Wallet catalogs are small. A complete snapshot is necessary to also retire wallets
        # that disappeared from the source user's read scope, without committing a partial page.
        state = self.ReplShare
        state.wallet_seen = set()
        state.wallet_expected = 0
        with self.env.cr.savepoint():
            super()._download_from_json2(model_name, limit, False, {'store_ids': 'many2many'}, True,
                                         list(scope & fields.Domain(extra_domain or [])))
            if len(state.wallet_seen) != state.wallet_expected:
                raise ValidationError(_('Invalid Central wallet catalog.'))
            if not extra_domain:
                stale = self.env['ab_sales_cashier_account'].sudo().search(fields.Domain('reference', 'not in', list(state.wallet_seen)))
                stale.write({'active': False})
        if commit:
            self.env.cr.commit()

    def _get_server_updates_count(self, domain):
        count = super()._get_server_updates_count(domain)
        if self.ReplShare.model_name == 'ab_sales_cashier_account':
            self.ReplShare.wallet_expected = count
        return count

    def _get_server_updates(self, domain, fields_to_get, limit, order_by='write_date, id'):
        rows = super()._get_server_updates(domain, fields_to_get, limit, order_by)
        if not rows or self.ReplShare.model_name != 'ab_sales_cashier_account':
            return rows
        conn = self.ReplShare.conn
        ctx = {'context': {'active_test': False}}
        store_ids = {i for row in rows for i in row['store_ids']}
        remote = conn.execute_kw('ab_store', 'search_read', [[('id', 'in', sorted(store_ids))]],
                                 dict(ctx, fields=['code'])) if store_ids else []
        # Ordinary ab_store replication preserves source IDs. Check the code too:
        # a local ID collision is not proof that this branch has the right store.
        local = self.env['ab_store'].sudo().browse(sorted(store_ids)).exists()
        local_codes = {s.id: s.code for s in local}
        self.ReplShare.wallet_stores = {r['id'] for r in remote if r['code'] and local_codes.get(r['id']) == r['code']}
        # An M2M read can return [] because of source store record rules. Confirm that
        # the relation really is empty before publishing that row to every local store.
        empty = [r['id'] for r in rows if not r['store_ids']]
        self.ReplShare.global_wallet_ids = set(conn.execute_kw('ab_sales_cashier_account', 'search',
            [[('id', 'in', empty), ('store_ids', 'in', [False])]], ctx)) if empty else set()
        return rows

    def _replicate_main_fields(self, rec):
        state = self.ReplShare
        if state.model_name != 'ab_sales_cashier_account':
            return super()._replicate_main_fields(rec)
        Wallet = self.env['ab_sales_cashier_account'].sudo().with_context(active_test=False, replication=True)
        reference = rec['reference']
        if reference in state.wallet_seen:
            raise ValidationError(_('Invalid Central wallet catalog.'))
        state.wallet_seen.add(reference)
        wallet = Wallet.search(fields.Domain('reference', '=', reference), limit=1)
        assigned = rec['store_ids']
        if (not assigned and rec['id'] not in state.global_wallet_ids) or any(i not in state.wallet_stores for i in assigned):
            wallet.write({'active': False})
            return
        values = {k: rec[k] for k in ('code', 'name', 'active', 'sequence', 'account_type', 'allow_collection', 'allow_refund',
                                       'notes', 'show_balance_to_cashier')}
        values.update(store_ids=[fields.Command.set(assigned)])
        if wallet:
            wallet.write(values)
        else:
            Wallet.create(dict(values, reference=reference))

    def _replicate_extra_fields(self, extra_fields, rec):
        # Wallet store links were applied with the UUID-matched local record above.
        if self.ReplShare.model_name != 'ab_sales_cashier_account':
            return super()._replicate_extra_fields(extra_fields, rec)
