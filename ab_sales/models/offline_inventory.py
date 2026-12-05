"""Store totals with private batch evidence for locally assigned stores only."""
from collections import defaultdict
from hashlib import sha256
import json
import math
from urllib.parse import urlsplit

import requests
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, LockError, UserError, ValidationError
from odoo.tools import config
from odoo.addons.ab_odoo_connect.json2 import Json2Client, connection_parameters, decrypt_secret, encrypt_secret


class OfflineInventory(models.Model):
    _inherit = 'ab_sales_inventory'

    inventory_batches_json = fields.Json(readonly=True, copy=False, groups='base.group_system')
    catalog_destination = fields.Char(compute='_compute_catalog_destination', store=True, index=True, groups='base.group_system')
    _snapshot_store_product = models.UniqueIndex(
        '(store_id, product_id) WHERE inventory_batches_json IS NOT NULL AND product_id IS NOT NULL')

    @api.depends('inventory_batches_json')
    def _compute_catalog_destination(self):
        for row in self:
            row.catalog_destination = (row.inventory_batches_json or {}).get('destination')

    def _offline_replica(self):
        return self.env['ab_replica_db'].get_current_from_config()

    def _offline_enabled(self):
        # An existing v3 installation retains ownership of its pending journal.
        return bool('ab_branch_sync_operation' not in self.env and int(config.get('db_serial', 0) or 0) > 0)

    def _offline_client(self):
        cfg = connection_parameters(self.env)
        if not all(cfg[k] for k in ('url', 'database', 'key')):
            return None
        url = urlsplit(cfg['url'])
        if url.scheme not in ('https', 'http') or not url.hostname or url.username or url.password or url.query or url.fragment:
            raise ValidationError(_('Configure a valid Central URL.'))
        return Json2Client(cfg['url'], cfg['database'], decrypt_secret(cfg['key']), cfg['origin'])

    def _offline_destination(self):
        cfg = connection_parameters(self.env)
        return sha256(json.dumps([cfg['origin'], cfg['url'], cfg['database'], self._offline_replica().db_serial]).encode()).hexdigest()

    def _known_stock_central(self):
        key = 'ab_sales.stock_scope.' + self._offline_destination()
        return json.loads(self.env['ir.config_parameter'].sudo().get_param(key, '{}')).get('central')

    def _offline_fetch(self, products, selected=None, chain=False, allow_fallback=True, persist=True, skip_busy=False, warm=False):
        """Return the response itself when online. Only transport outages use cached facts."""
        replica = self._offline_replica()
        allowed = replica.allowed_sales_store_ids.filtered(lambda s: s.active and s.allow_sale)
        if not replica.active or (selected and selected not in allowed):
            raise AccessError(_('This store is unavailable for native sales.'))
        products = products.filtered(lambda p: not p.is_service)
        if not products:
            return {}
        products.check_access('read')
        destination = self._offline_destination()
        denial_key = 'ab_sales.stock_denied.' + destination
        client = self._offline_client()
        response = None
        if client:
            try:
                response = client.request('sales_stock', {'codes': list(set(products.mapped('code'))),
                                                         'store': selected.code if selected else False})
            except requests.exceptions.SSLError:
                return {}
            except (requests.Timeout, requests.ConnectionError):
                pass
            except requests.HTTPError as exc:
                if exc.response is not None and exc.response.status_code in (401, 403):
                    # A subsequent timeout must not revive pre-denial stock,
                    # even if the calling POS transaction later rolls back.
                    with self.env.registry.cursor() as cr:
                        self.with_env(self.env(cr=cr)).env['ir.config_parameter'].sudo().set_param(
                            denial_key, fields.Datetime.to_string(fields.Datetime.now()))
                if exc.response is None or exc.response.status_code not in (502, 503, 504):
                    return {}
            except (UserError, requests.RequestException):
                # Central returned no usable stock. Never substitute cached
                # balances for an explicit rejection or an invalid reply.
                return {}
        cache = self.sudo()
        params = self.env['ir.config_parameter'].sudo()
        scope_key = 'ab_sales.stock_scope.' + destination
        if response is None:
            if not allow_fallback:
                return {}
            denied = params.search([('key', '=', denial_key)], limit=1).value
            if chain:
                scope = json.loads(params.get_param(scope_key, '{}'))
                rows = cache.search([('product_id', 'in', products.ids), ('store_id', 'in', scope.get('stores', [])),
                                     ('last_sync_at', '>=', scope['since'])] +
                                    ([('last_sync_at', '>', denied)] if denied else [])) if scope else cache.browse()
                return {p.id: [(r.store_id, r.balance, r.last_sync_at) for r in rows if r.product_id == p] for p in products}
            if not selected:
                return {}
            rows = cache.search([('product_id', 'in', products.ids), ('store_id', '=', selected.id)])
            return {r.product_id.id: dict(r.inventory_batches_json, cached=True) for r in rows
                    if (r.inventory_batches_json or {}).get('destination') == destination
                    and (not denied or r.inventory_batches_json['at'] > denied)}
        if (response.get('origin') != client.origin or response.get('serial') != replica.db_serial
                or not response.get('central') or not isinstance(response.get('stores'), dict)):
            raise ValidationError(_('Invalid central connection response.'))
        server_allowed = set(response['allowed'])
        if selected and selected.code not in server_allowed:
            raise AccessError(_('This store is unavailable for native sales.'))
        visible = self.env['ab_store'].sudo().search([('code', 'in', response['visible'])], order='id')
        stores = visible.filtered(lambda s: s.code in response['stores'])
        prior = json.loads(params.get_param(scope_key, '{}'))
        if prior.get('central') and prior['central'] != response['central']:
            raise AccessError(_('Central connection details do not match this branch.'))
        if persist or warm:
            if skip_busy or warm:
                # SKIP LOCKED may acquire some rows before raising. Roll those
                # locks back and leave the catalog cursor on this page.
                try:
                    with self.env.cr.savepoint(flush=False):
                        stores.lock_for_update(allow_referencing=True)
                    persist = True
                except LockError:
                    if not warm:
                        return {}
                    persist = False  # Use live facts even when another till holds the cache lock.
            else:
                stores.lock_for_update(allow_referencing=True)
        server_detail_ids = (allowed & visible.filtered(lambda s: s.code in server_allowed)).ids
        revoked = set(prior.get('details', [])) - set(server_detail_ids)
        hidden = set(prior.get('stores', [])) - set(visible.ids)
        # A display read need not initialize/expand the cache scope. Always
        # invalidate withdrawn access, even if we're only displaying balances.
        if (persist or revoked or hidden) and (prior.get('details') != server_detail_ids or prior.get('stores') != visible.ids):
            if revoked:
                cache.search([('store_id', 'in', list(revoked))]).write({'inventory_batches_json': {}})
            if hidden:
                cache.search([('store_id', 'in', list(hidden))]).write({
                    'inventory_batches_json': {}, 'balance': 0, 'last_sync_at': False})
            params.set_param(scope_key, json.dumps({'central': response['central'], 'stores': visible.ids,
                'details': server_detail_ids, 'since': prior.get('since') or fields.Datetime.to_string(fields.Datetime.now())}))
        by_serial = {p.eplus_serial: p for p in products if p.eplus_serial}
        existing = cache.search([('store_id', 'in', stores.ids), '|', ('product_id', 'in', products.ids),
                                 ('product_eplus_serial', 'in', list(by_serial))])
        lookup = {}
        for row in existing:
            product = row.product_id or by_serial.get(row.product_eplus_serial)
            if not product or product not in products or (row.product_eplus_serial and
                    by_serial.get(row.product_eplus_serial, product) != product):
                raise ValidationError(_('Invalid central stock snapshot.'))
            lookup[row.store_id.id, product.id] = row
        if len(existing) != len(lookup):
            raise ValidationError(_('A product can have only one inventory record per branch.'))
        selected_facts = {}
        now = fields.Datetime.now()
        chain_rows = defaultdict(list)
        for store in stores:
            entries = response['stores'][store.code]
            for product in products:
                entry = entries.get(product.code)
                row = lookup.get((store.id, product.id))
                if entry is None:
                    # Missing catalog match is not a verified zero.
                    if row and (row.inventory_batches_json or row.balance or row.last_sync_at):
                        row.write({'inventory_batches_json': {}, 'balance': 0, 'last_sync_at': False})
                    continue
                if (entry['unit'] != product.uom_id.with_context(lang='en_US').name
                        or entry['factor'] != product.uom_id.factor or not math.isfinite(entry['balance'])):
                    raise ValidationError(_('Synchronize the selling units for %s with central.', product.code))
                facts = {}
                if store in allowed and store.code in server_allowed:
                    batches = entry['batches']
                    if not isinstance(batches, list) or any(
                            type(b['source_id']) is not int or b['qty'] <= 0
                            or not all(math.isfinite(b[k]) for k in ('qty', 'price', 'cost'))
                            for b in batches):
                        raise ValidationError(_('Invalid central stock snapshot.'))
                    facts = {'batches': batches, 'central': response['central'], 'destination': destination,
                             'balance': entry['balance'], 'at': fields.Datetime.to_string(now),
                             'factor': entry['factor'], 'unit': entry['unit'], 'revision': entry['revision'],
                             'reflected': entry.get('reflected', {}),
                             'shortage_reflected': entry.get('shortage_reflected', {})}
                    if store == selected:
                        selected_facts[product.id] = facts
                vals = {'balance': entry['balance'], 'last_sync_at': now, 'inventory_batches_json': facts}
                chain_rows[product.id].append((store, entry['balance'], now))
                if not persist:
                    continue
                if row:
                    row.write(dict(vals, product_id=product.id, product_code=product.code))
                else:
                    if product.eplus_serial:
                        vals['product_eplus_serial'] = product.eplus_serial
                    cache.create(dict(vals, store_id=store.id, product_id=product.id, product_code=product.code))
        return chain_rows if chain else selected_facts

    def _refresh_offline_catalog(self):
        self.check_access('write')
        if not self._offline_client():
            return
        params = self.env['ir.config_parameter'].sudo()
        key = 'ab_sales.stock_cursor.' + self._offline_destination()
        cursor = int(params.get_param(key, '0'))
        products = self.env['ab_product'].search([('id', '>', cursor), ('code', '!=', False),
                                                  ('is_service', '=', False)], order='id', limit=200)
        if products:
            results = self._offline_fetch(products, chain=True, allow_fallback=False, skip_busy=True)
            if not results:
                return
        params.set_param(key, products[-1].id if len(products) == 200 else 0)
        if len(products) == 200 and self.env.context.get('cron_id'):
            self.env.ref('ab_sales.ir_cron_update_balance_default_sales_store')._trigger()

    def btn_update_balance_default_sales_store(self):
        if self._offline_enabled():
            return self._refresh_offline_catalog()
        return super().btn_update_balance_default_sales_store()

    def btn_update_balance_per_pos(self):
        if self._offline_enabled():
            return self._refresh_offline_catalog()
        return super().btn_update_balance_per_pos()

    def btn_update_balance_total(self):
        if self._offline_enabled():
            return self._refresh_offline_catalog()
        return super().btn_update_balance_total()

    def _offline_stock(self, store, products, *, persist=False, warm=False):
        facts = self._offline_fetch(products, store, persist=persist, warm=warm)
        # Reporting acknowledgments are not inventory acknowledgments. Keep
        # reservations until the inventory authority explicitly reconciles them.
        lines = self.env['ab_sales_line'].sudo().with_context(active_test=False).search([
            ('header_id.store_id', '=', store.id), ('header_id.sync_state', '!=', False),
            ('header_id.status', 'in', ('pending', 'saved')), ('product_id', 'in', products.ids)])
        reserved = defaultdict(float)
        unassigned = defaultdict(float)
        applied = {}
        for line in lines:
            evidence = line.stock_evidence_json or {}
            snapshot = facts.get(line.product_id.id, {})
            tokens = (line.header_id.sync_json or {}).get('events', [])
            if not snapshot or not tokens:
                continue
            token = tokens[0]['payload']['token']
            key = (token, line.product_id.id)
            credit = applied.setdefault(key, snapshot.get('reflected', {}).get(token, 0))
            for allocation in evidence.get('allocations', []):
                used = min(credit, allocation['qty'])
                credit -= used
                reserved[evidence['central'], line.product_id.id, allocation['source_id']] += allocation['qty'] - used
            uncovered = evidence.get('uncovered', 0)
            credits = snapshot.get('shortage_reflected', {})
            if credits and snapshot.get('central') == evidence.get('central'):
                # Only a movement reflected in THIS snapshot releases the
                # uncovered reservation. Older offline snapshots still reserve it.
                uncovered = max(0, uncovered - credits.get(line._shortage_line_key(token), 0))
            used = min(credit, uncovered)
            applied[key] = credit - used
            unassigned[line.product_id.id] += uncovered - used
        result = {}
        for product in products:
            snapshot = facts.get(product.id, {})
            if snapshot and (snapshot['unit'] != product.uom_id.with_context(lang='en_US').name
                             or snapshot['factor'] != product.uom_id.factor):
                raise ValidationError(_('Synchronize the selling units for %s with central.', product.code))
            batches = []
            remaining = unassigned[product.id] + sum(qty for (central, pid, _), qty in reserved.items()
                                                      if central == snapshot.get('central') and pid == product.id)
            for batch in sorted(snapshot.get('batches', []), key=lambda b: (not b['expiry'], b['expiry'], b['source_id'])):
                held = min(batch['qty'], reserved[snapshot['central'], product.id, batch['source_id']])
                qty = batch['qty'] - held
                remaining -= held
                if qty > 0 and (not batch['expiry'] or fields.Date.to_date(batch['expiry']) >= fields.Date.context_today(store)):
                    batches.append(dict(batch, qty=qty, source_identity=f"{snapshot['central']}:{batch['source_id']}"))
            for batch in batches:
                held = min(batch['qty'], max(0, remaining))
                batch['qty'] -= held
                remaining -= held
            result[product.id] = (snapshot, [b for b in batches if b['qty'] > 0])
        return result


class ReplicaScope(models.Model):
    _inherit = 'ab_replica_db'

    def action_sync_sales_reports(self):
        self.ensure_one()
        if self != self.env['ab_sales_inventory']._offline_replica():
            raise AccessError(_('This store is unavailable for native sales.'))
        return self.env['ab_sales_header'].action_sync_offline_sales()

    def write(self, values):
        affected = bool({'allowed_sales_store_ids', 'active', 'db_serial'} & values.keys())
        current = self.env['ab_sales_inventory']._offline_replica()
        previous = current.allowed_sales_store_ids if affected and current and current in self else self.env['ab_store']
        result = super().write(values)
        if previous:
            current = self.env['ab_sales_inventory']._offline_replica()
            removed = previous - (current.allowed_sales_store_ids if current.active else self.env['ab_store'])
            if removed:
                self.env['ab_sales_inventory'].sudo().search([('store_id', 'in', removed.ids)]).write({'inventory_batches_json': {}})
        return result


class BranchParameters(models.Model):
    _inherit = 'ir.config_parameter'

    @api.model_create_multi
    def create(self, vals_list):
        return super().create([dict(vals, value=encrypt_secret(vals['value']))
            if vals.get('key') == 'ab_central_branch_connection.api_key' and vals.get('value') else vals
            for vals in vals_list])

    def write(self, vals):
        if vals.get('value'):
            secrets = self.filtered(lambda p: vals.get('key', p.key) == 'ab_central_branch_connection.api_key')
            if secrets:
                super(BranchParameters, secrets).write(dict(vals, value=encrypt_secret(vals['value'])))
                self = self - secrets
        return super().write(vals) if self else True
