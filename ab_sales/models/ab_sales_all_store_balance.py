import logging
from datetime import datetime

from odoo import fields, models
from odoo.exceptions import AccessError, UserError


_logger = logging.getLogger(__name__)


class AllStoreBalance(models.AbstractModel):
    _name = 'ab_sales_all_store_balance'
    _description = 'All Store Balance Reader'

    def _stores(self):
        return self.env['ab_sales_branch_client']._stores()

    def _read(self, product_serials):
        serials = sorted({int(value) for value in product_serials or [] if value and int(value) > 0})
        products = self.env['ab_product'].with_context(active_test=False).search(
            fields.Domain('eplus_serial', 'in', serials))
        snapshot = self._read_products(products)
        by_id = {product.id: product.eplus_serial for product in products}
        totals = dict.fromkeys(serials, 0.0)
        for product_id, balance in snapshot['totals'].items():
            totals[by_id[product_id]] += balance
        return dict(snapshot, totals=totals,
                    balances={(store_id, by_id[product_id]): value
                              for (store_id, product_id), value in snapshot['balances'].items()},
                    metadata={(store_id, by_id[product_id]): value
                              for (store_id, product_id), value in snapshot['metadata'].items()},
                    available_serials=list({by_id[product_id] for product_id in snapshot['available_product_ids']}))

    def _read_products(self, products):
        products.check_access('read')
        stores = self._stores()
        result = {'totals': dict.fromkeys(products.ids, 0.0), 'balances': {}, 'metadata': {},
                  'success': True, 'fetched_at': False, 'unmapped_store_ids': []}
        serials = {product.eplus_serial: product.id for product in products if product.eplus_serial}
        rows = self.env['ab_sales_inventory'].sudo().search(
            fields.Domain('store_id', 'in', stores.ids)
            & (fields.Domain('product_id', 'in', products.ids)
               | (fields.Domain('product_id', '=', False)
                  & fields.Domain('product_eplus_serial', 'in', list(serials)))))
        rows = rows.sorted(lambda row: (row.balance_refreshed_at or row.branch_refreshed_at or datetime.min,
                                        row.id), reverse=True)
        for row in rows:
            product_id = row.product_id.id or serials[row.product_eplus_serial]
            pair = (row.store_id.id, product_id)
            if pair in result['balances']:
                continue
            result['balances'][pair] = row.balance
            timestamp = row.balance_refreshed_at or row.branch_refreshed_at
            result['metadata'][pair] = {
                'source': row.balance_source or 'branch_api',
                'refreshed_at': fields.Datetime.to_string(timestamp) if timestamp else False,
            }
            result['totals'][product_id] += row.balance
        result['available_product_ids'] = list({product_id for _, product_id in result['balances']})
        stamps = [row['refreshed_at'] for row in result['metadata'].values() if row['refreshed_at']]
        result['fetched_at'] = min(stamps) if stamps else False
        return result

    def _read_live(self, product):
        product.ensure_one()
        product.check_access('read')
        result = {'balances': {}, 'metadata': {}, 'initial_error': False,
                  'cached_fallback': False, 'unavailable_reasons': {}}
        cached = self._read_products(product)
        if not product.code:
            result['unavailable_reasons'] = {
                store.id: self.env._('Some products are unavailable at the branch.')
                for store in self._stores()}
            return result
        for store in self._stores():
            try:
                snapshot = self.env['ab_sales_branch_client']._product_balance_snapshot(store, product)
                if len(snapshot) != 1:
                    raise UserError(self.env._('The branch returned invalid stock data.'))
                row = snapshot[0]
                result['balances'][(store.id, product.id)] = row['balance']
                result['metadata'][(store.id, product.id)] = {
                    'source': 'branch_api', 'refreshed_at': row['last_sync_at']}
            except (AccessError, UserError):
                _logger.warning('Branch stock read failed for store %s', store.id, exc_info=True)
                pair = (store.id, product.id)
                if pair in cached['balances']:
                    result['balances'][pair] = cached['balances'][pair]
                    result['metadata'][pair] = dict(cached['metadata'][pair], source='cache')
                    result['cached_fallback'] = True
                result['unavailable_reasons'][store.id] = self.env._('Branch stock is unavailable.')
        return result

    def _refresh(self, scheduled=False):
        return self.env['ab_sales_inventory']._api_refresh_stores(self._stores(), scheduled=scheduled)
