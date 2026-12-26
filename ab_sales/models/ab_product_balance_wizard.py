# models/ab_product_balance_wizard.py
from odoo import models, fields, api, _
from odoo.exceptions import AccessError, UserError


class AbProductBalanceWizard(models.TransientModel):
    _name = 'ab_product_balance_wizard'
    _description = 'Product Balance Wizard'

    product_id = fields.Many2one('ab_product')
    balance_html = fields.Html(string="Store Balances", compute='_compute_balance_html')

    balance_data = fields.Json(string="Store Balances", compute='_compute_balance_data')

    @api.model
    def _branch_api_unavailable_reason(self, store, config):
        if not store.code:
            return _('This branch has no store code.')
        if not config:
            return _('Branch API is not configured.')
        if (not store.active or not store.allow_sale or not store.code
                or config.db_serial <= 0 or config.enrollment_state != 'ready'
                or not config.api_key):
            return _('Branch API connection is not ready.')
        return False

    @api.depends('product_id')
    def _compute_balance_data(self):
        reader = self.env['ab_sales_all_store_balance']
        central = self.env['ab_sales_central_balance']
        for wizard in self:
            rows = []
            product = wizard.product_id
            initial_error = False
            if product:
                store_id = self.env.context.get('balance_store_id') or self.env['ab_sales_header']._get_default_store_id()
                store = self.env['ab_store'].search(
                    fields.Domain('id', '=', store_id) & self.env['ab_sales_header']._get_allowed_store_domain(),
                    limit=1) if store_id else self.env['ab_store']
                try:
                    rows = central.popup_rows(product, store) if store else []
                    if not store:
                        raise UserError(_('Central balance is unavailable.'))
                except AccessError:
                    # A denied live read must not reveal an earlier snapshot.
                    initial_error = _('Central balance is unavailable.')
                except UserError:
                    initial_error = _('Central balance refresh failed. Saved balances may be stale.')
                    cached = reader._read_central_products(product)
                    for cached_store in reader._central_stores():
                        pair = (cached_store.id, product.id)
                        available = pair in cached['balances']
                        rows.append({
                            'store_id': cached_store.code,
                            'store_name': cached_store.display_name,
                            'store_code': cached_store.code or '',
                            'balance': cached['balances'][pair] if available else False,
                            'cached_fallback': available,
                            'source': cached['metadata'].get(pair, {}).get('source', 'unavailable'),
                            'refreshed_at': cached['metadata'].get(pair, {}).get('refreshed_at', False),
                            'can_refresh': False,
                            'unavailable_reason': False if available else _('Central balance is unavailable.'),
                        })
            wizard.balance_data = {'product_id': product.id or False, 'rows': rows,
                                   'initial_error': initial_error}

    @api.model
    def refresh_branch_balance(self, product_id, store_id):
        """Read one transfer branch for this informational popup, without E-Plus access.

        Like the central breakdown, this read can cross the employee's sales scope.
        Only this fixed read operation is elevated; transaction permissions are unchanged.
        """
        self.check_access('read')
        if (type(product_id) is not int or product_id <= 0
                or type(store_id) is not int or store_id <= 0):
            raise UserError(_('A valid product and branch are required.'))
        product = self.env['ab_product'].browse(product_id).exists()
        product.check_access('read')
        if not product or not product.code:
            raise UserError(_('Some products are unavailable at the branch.'))
        # Validate transfer eligibility anew; never trust client-supplied row metadata.
        store = self.env['ab_sales_all_store_balance']._stores().filtered(lambda s: s.id == store_id)
        if not store:
            raise AccessError(_('This store is not allowed.'))
        config = self.env['ab_sales_branch_rpc_config'].sudo().search(
            fields.Domain('active', '=', True) & fields.Domain('store_id', '=', store.id), limit=1)
        reason = self._branch_api_unavailable_reason(store, config)
        if reason:
            raise UserError(reason)
        rows = self.env['ab_sales_branch_client']._product_balance_snapshot(store, product)
        if not isinstance(rows, list) or len(rows) != 1:
            raise UserError(_('The branch returned invalid stock data.'))
        try:
            self.env['ab_sales_branch_client']._validate_balance_rows(store, rows)
            fetched = rows[0].get('last_sync_at')
            if not isinstance(fetched, str) or not fetched:
                raise ValueError('Missing branch timestamp')
            fetched = fields.Datetime.to_datetime(fetched)
        except (TypeError, ValueError, OverflowError):
            raise UserError(_('The branch returned invalid stock data.')) from None
        return {'product_id': product.id, 'store_id': store.id,
                'balance': rows[0]['balance'], 'source': 'branch_api',
                'refreshed_at': fields.Datetime.to_string(fetched)}

    @api.depends('product_id')
    def _compute_balance_html(self):
        for wiz in self:
            if wiz.product_id:
                wiz.balance_html = wiz.product_id._get_all_stores_balance_html(
                    [wiz.product_id.eplus_serial]
                )
            else:
                wiz.balance_html = ""
