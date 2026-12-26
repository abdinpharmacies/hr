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

    def _central_stores(self):
        codes = self.env['ab_sales_central_balance']._store_codes()
        return self.env['ab_store'].sudo().search(fields.Domain('code', 'in', codes), order='name, id')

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
                    fetched_at_by_serial={by_id[product_id]: value
                                          for product_id, value in snapshot['fetched_at_by_product'].items()},
                    available_serials=list({by_id[product_id] for product_id in snapshot['available_product_ids']}))

    def _read_products(self, products):
        products.check_access('read')
        stores = self._stores()
        result = {'totals': dict.fromkeys(products.ids, 0.0), 'balances': {}, 'metadata': {},
                  'success': True, 'fetched_at': False, 'unmapped_store_ids': [],
                  'fetched_at_by_product': dict.fromkeys(products.ids, False)}
        serials = {product.eplus_serial: product.id for product in products if product.eplus_serial}
        rows = self.env['ab_sales_inventory'].sudo().search(
            fields.Domain('store_id', 'in', stores.ids)
            & fields.Domain('balance_refreshed_at', '!=', False)
            & (fields.Domain('product_id', 'in', products.ids)
               | (fields.Domain('product_id', '=', False)
                  & fields.Domain('product_eplus_serial', 'in', list(serials)))))
        rows = rows.sorted(lambda row: (row.balance_refreshed_at or datetime.min,
                                        row.id), reverse=True)
        for row in rows:
            product_id = row.product_id.id or serials.get(row.product_eplus_serial)
            if not product_id:
                continue
            pair = (row.store_id.id, product_id)
            if pair in result['balances']:
                continue
            result['balances'][pair] = row.balance
            timestamp = row.balance_refreshed_at
            result['metadata'][pair] = {
                'source': 'branch',
                'refreshed_at': fields.Datetime.to_string(timestamp) if timestamp else False,
            }
            result['totals'][product_id] += row.balance
            previous = result['fetched_at_by_product'][product_id]
            refreshed_at = result['metadata'][pair]['refreshed_at']
            if not previous or refreshed_at < previous:
                result['fetched_at_by_product'][product_id] = refreshed_at
        counts = {}
        for _, product_id in result['balances']:
            counts[product_id] = counts.get(product_id, 0) + 1
        result['available_product_ids'] = [product_id for product_id in products.ids
                                           if stores and counts.get(product_id, 0) == len(stores)]
        stamps = [stamp for stamp in result['fetched_at_by_product'].values() if stamp]
        result['fetched_at'] = min(stamps) if stamps else False
        return result

    def _read_live(self, product):
        product.ensure_one()
        product.check_access('read')
        result = {'balances': {}, 'metadata': {}, 'initial_error': False,
                  'cached_fallback': False, 'unavailable_reasons': {}}
        if not product.code:
            result['unavailable_reasons'] = {
                store.id: self.env._('Central balance is unavailable.')
                for store in self._central_stores()}
            return result
        central = self.env['ab_sales_central_balance']
        if central._settings():
            try:
                central.refresh(product)
            except AccessError:
                result['initial_error'] = self.env._('Central balance is unavailable.')
                return result
            except UserError:
                _logger.warning('Central stock read failed', exc_info=True)
                result['initial_error'] = self.env._('Central balance refresh failed. Saved balances may be stale.')
        cached = self._read_central_products(product)
        result['balances'] = cached['balances']
        result['metadata'] = cached['metadata']
        result['cached_fallback'] = bool(result['initial_error'] and cached['balances'])
        for store in self._central_stores():
            if (store.id, product.id) not in cached['balances']:
                result['unavailable_reasons'][store.id] = self.env._('Central balance is unavailable.')
        return result

    def _read_central_products(self, products):
        products.check_access('read')
        stores = self._central_stores()
        result = {'balances': {}, 'metadata': {}}
        serials = {product.eplus_serial: product.id for product in products if product.eplus_serial}
        rows = self.env['ab_sales_inventory'].sudo().search(
            fields.Domain('store_id', 'in', stores.ids)
            & (fields.Domain('product_id', 'in', products.ids)
               | (fields.Domain('product_id', '=', False)
                  & fields.Domain('product_eplus_serial', 'in', list(serials)))))
        central = self.env['ab_sales_central_balance']
        settings = central._settings()
        scope = central._scope(stores, settings) if settings and stores else False
        rows = rows.sorted(lambda row: (row.central_refreshed_at or datetime.min, row.id), reverse=True)
        for row in rows:
            if not scope or row.central_scope != scope[0] or not row.central_refreshed_at:
                continue
            product_id = row.product_id.id or serials.get(row.product_eplus_serial)
            if not product_id:
                continue
            pair = (row.store_id.id, product_id)
            if pair in result['balances']:
                continue
            result['balances'][pair] = row.central_balance
            result['metadata'][pair] = {
                'source': 'central',
                'refreshed_at': fields.Datetime.to_string(row.central_refreshed_at),
            }
        return result

    def _refresh(self, scheduled=False):
        return self.env['ab_sales_inventory']._api_refresh_stores(self._stores(), scheduled=scheduled)
