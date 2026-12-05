"""Store-scoped native movement quantities during a staged legacy conversion."""
from decimal import Decimal

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError

_POSTING = object()
_PRECISION = Decimal('0.00000001')


class Store(models.Model):
    _inherit = 'ab_store'

    live_replica_id = fields.Many2one('ab_replica_db', compute='_compute_native_ledger', groups='base.group_system')
    native_ledger_origin = fields.Char(compute='_compute_native_ledger', groups='base.group_system')
    rollout_id = fields.Many2one('ab_inventory_rollout', compute='_compute_native_ledger', groups='base.group_system')
    native_ledger_start_serial = fields.Integer(compute='_compute_native_ledger', groups='base.group_system')

    def _compute_native_ledger(self):
        configs = self.env['ab_store_native_ledger'].sudo().search([('store_id', 'in', self.ids)])
        by_store = {config.store_id.id: config for config in configs}
        for store in self:
            config = by_store.get(store.id)
            store.live_replica_id = config.live_replica_id if config else False
            store.rollout_id = config.rollout_id if config else False
            store.native_ledger_origin = config.origin if config else False
            store.native_ledger_start_serial = config.start_serial if config else 0


class StoreLedger(models.Model):
    _name = 'ab_store_native_ledger'
    _description = 'Store native ledger activation'

    store_id = fields.Many2one('ab_store', required=True, ondelete='restrict')
    rollout_id = fields.Many2one('ab_inventory_rollout', readonly=True, ondelete='restrict')
    live_replica_id = fields.Many2one('ab_replica_db', readonly=True, ondelete='restrict')
    origin = fields.Char(required=True)
    start_serial = fields.Integer(required=True)
    _store_unique = models.Constraint('UNIQUE(store_id)', 'The store already has a native ledger.')


class StorePackage(models.Model):
    _name = 'ab_store_native_package'
    _description = 'Verified store stock unit'

    store_id = fields.Many2one('ab_store', required=True, ondelete='restrict', index=True)
    product_id = fields.Many2one('ab_product', required=True, ondelete='restrict', index=True)
    large_unit_id = fields.Many2one('ab_product_uom', required=True, ondelete='restrict')
    reference_id = fields.Many2one('ab_product_uom', required=True, ondelete='restrict')
    large_factor = fields.Float(required=True, digits=(24, 8))
    small_per_box = fields.Integer(required=True)
    _store_product = models.Constraint('UNIQUE(store_id, product_id)', 'Duplicate store product unit.')


class Movement(models.Model):
    _inherit = 'ab_inventory'

    native_reference_qty = fields.Float(readonly=True, copy=False, digits=(24, 8))
    native_source_unit_id = fields.Many2one('ab_product_uom', readonly=True, copy=False, ondelete='restrict')
    _native_document = models.UniqueIndex(
        '(store_id, model_ref, res_id) WHERE native_source_unit_id IS NOT NULL')

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.context.get('_store_native_posting') is not _POSTING:
            default_store = self.default_get(['store_id']).get('store_id') if any(
                'store_id' not in v for v in vals_list) else False
            stores = self.env['ab_store'].sudo().browse(
                [sid for v in vals_list if (sid:= v.get('store_id', default_store))])
            if stores.filtered('native_ledger_origin') or any({'native_reference_qty', 'native_source_unit_id'} & v.keys() for v in vals_list):
                raise AccessError(_('Post inventory through its source document.'))
        return super().create(vals_list)

    def write(self, vals):
        target = self.env['ab_store'].sudo().browse(vals.get('store_id')) if vals.get('store_id') else False
        if ((target and target.native_ledger_origin) or self.sudo().store_id.filtered('native_ledger_origin')
                or {'native_reference_qty', 'native_source_unit_id'} & vals.keys()):
            raise AccessError(_('Posted store movements are immutable.'))
        return super().write(vals)

    def unlink(self):
        if self.sudo().store_id.filtered('native_ledger_origin'):
            raise AccessError(_('Posted store movements are immutable.'))
        return super().unlink()


class StoreProcess(models.AbstractModel):
    _inherit = 'ab_inventory_process'

    def _staged_store(self, store_id):
        store = self.env['ab_store'].browse(store_id)
        return store if store_id and store.sudo().native_ledger_origin else self.env['ab_store']

    def _supports_native_stock(self, store_id=None):
        return bool(self._staged_store(store_id)) or super()._supports_native_stock(store_id)

    def _store_package(self, store, product, packages=None):
        if store.sudo().rollout_id or store.sudo().live_replica_id:
            # Current catalog supplies selling units; the immutable source supplies physical conversion.
            unit = product.uom_id
            factor = product._stock_unit_factor(unit)
            return self.env['ab_store_native_package'].new({'store_id':store.id, 'product_id':product.id,
                'large_unit_id':unit.id, 'reference_id':product._stock_reference_unit().id, 'large_factor':float(factor)})
        package = packages.get(product.id) if packages is not None else self.env['ab_store_native_package'].sudo().search([
            ('store_id', '=', store.id), ('product_id', '=', product.id)], limit=1)
        if (not package or product.uom_id != package.large_unit_id
                or product._stock_reference_unit() != package.reference_id
                or product._stock_unit_factor(product.uom_id) != Decimal(str(package.large_factor))):
            raise ValidationError(_('The product is on hold pending store unit reconciliation.'))
        return package

    def _store_source_unit(self, store, source, packages=None):
        product = source.product_id
        package = self._store_package(store, product, packages)
        unit = source.uom_id
        if (unit.category_id != package.reference_id.category_id or
                (not (store.sudo().rollout_id or store.sudo().live_replica_id) and source.basis_box_factor != package.large_factor)):
            raise ValidationError(_('The product is on hold pending store unit reconciliation.'))
        return unit

    def _store_amount(self, source, value):
        factor = Decimal(str(source.basis_box_factor))
        pieces = Decimal(str(source.basis_physical_per_box))
        if not value.is_finite() or abs(value) > Decimal(2**31) * factor / pieces:
            raise ValidationError(_('Quantity must represent whole physical units for this store.'))
        small = value * pieces / factor
        physical = int(small.to_integral_value())
        native = (Decimal(physical) * factor / pieces).quantize(_PRECISION)
        if not (-(2**31) <= physical < 2**31) or not physical or native != value.quantize(_PRECISION):
            raise ValidationError(_('Quantity must represent whole physical units for this store.'))
        return physical, native

    def _check_staged_read(self, store_id):
        self._check_store(store_id)
        if not (self.env.user.has_group('ab_sales_inventory.group_native_sales_user')
                or self.env.user.has_group('ab_inventory.group_inventory_user')):
            self.env['ab_inventory'].check_access('read')

    def get_source_balances(self, store_id, product_id=None, before=None, include_zero=False):
        if not self._staged_store(store_id):
            self._require_native_stock(store_id)
            return super().get_source_balances(store_id, product_id=product_id, before=before,
                                               include_zero=include_zero)
        self._check_staged_read(store_id)
        return self._store_source_balances(store_id, [product_id] if product_id else None, before, None, include_zero)

    def _store_source_balances(self, store_id, product_ids=None, before=None, source_ids=None, include_zero=True, packages=None):
        store = self.env['ab_store'].sudo().browse(store_id)
        domain = [('store_id', '=', store_id), ('status', '=', 'saved')]
        if not store.live_replica_id:
            domain.append(('native_source_unit_id', '!=', False))
        if product_ids is not None:
            domain.append(('source_id.product_id', 'in', product_ids))
        if source_ids is not None:
            domain.append(('source_id', 'in', list(source_ids)))
        if before:
            domain.append(('create_date', '<', before))
        rows = self.env['ab_inventory'].sudo()._read_group(domain, ['source_id'], ['qty:sum'])
        if packages is None:
            product_ids = {source.product_id.id for source, physical in rows}
            records = self.env['ab_store_native_package'].sudo().search([
                ('store_id', '=', store_id), ('product_id', 'in', list(product_ids))])
            packages = {package.product_id.id: package for package in records}
        balances = {}
        for source, physical in rows:
            if not physical and not include_zero:
                continue
            package = packages.get(source.product_id.id)
            if not (package or store.rollout_id or store.live_replica_id) or min(
                    source.basis_physical_per_box, source.basis_box_factor, source.basis_unit_factor) <= 0:
                raise ValidationError(_('The product is on hold pending store unit reconciliation.'))
            # Round once per batch. Three physical thirds must add back to a full reference unit.
            reference = Decimal(physical) * Decimal(str(source.basis_box_factor)) / Decimal(str(source.basis_physical_per_box))
            balances[source.id] = float(reference.quantize(_PRECISION))
        return balances

    def get_balance(self, store_id, product_id=None, source_id=None, before=None):
        if not self._staged_store(store_id):
            return super().get_balance(store_id, product_id=product_id, source_id=source_id, before=before)
        self._check_staged_read(store_id)
        return sum(self._store_source_balances(store_id, [product_id] if product_id else None, before, [source_id] if source_id else None).values())

    def inventory_write(self, rec, qty, store_id, inventory_line=None, status='pending_main', sign=1):
        store = self._staged_store(store_id)
        if not store:
            return super().inventory_write(rec, qty, store_id, inventory_line=inventory_line, status=status, sign=sign)
        if inventory_line or status != 'saved' or sign not in (-1, 1) or qty <= 0:
            raise ValidationError(_('Post inventory through its source document.'))
        self._lock_stores([store_id])
        rec.ensure_one()
        source = rec.source_id
        product = source.product_id
        unit = self._store_source_unit(store, source)
        model = rec._name
        if model == 'ab_sales_stock_allocation':
            owner, header = rec.store_id, rec.sale_line_id.header_id
        elif model == 'ab_sales_stock_reversal':
            owner, header = rec.store_id, rec.sale_id
        elif model in ('ab_purchase_line', 'ab_purchase_notice_line', 'ab_purchase_ob_line'):
            header = rec.header_id
            owner = header.purchase_header_id.store_id if model == 'ab_purchase_notice_line' else header.store_id
        else:
            raise ValidationError(_('Post inventory through its source document.'))
        if owner != store:
            raise AccessError(_('The source document belongs to a different store.'))
        amount = Decimal(str(qty)) * sign
        if model not in ('ab_sales_stock_allocation', 'ab_sales_stock_reversal'):
            amount *= Decimal(str(source.basis_unit_factor))
        return self._post_staged_movement(rec, store, header, unit, amount)

    def _post_staged_movement(self, rec, store, header, unit, amount):
        """Post a validated document under the store stock lock, in reference units."""
        source, model = rec.source_id, rec._name
        if store.sudo().rollout_id and store.sudo().rollout_id.state != 'ready':
            raise ValidationError(_('Awaiting verified branch opening stock.'))
        physical, native = self._store_amount(source, amount)
        Move = self.env['ab_inventory'].sudo()
        existing = Move.search([('store_id', '=', store.id), ('model_ref',
                                                              '=', model), ('res_id', '=', rec.id)], limit=1)
        if existing:
            if (existing.source_id != source or existing.qty != physical or existing.native_source_unit_id != unit
                    or existing.native_reference_qty != float(native)):
                raise ValidationError(_('The submitted movement differs from the purchase line.'))
            if existing.status != 'saved':
                if (model != 'ab_purchase_line' or existing.status not in ('pending_main', 'pending_store')
                        or header.status != 'pending' or not header.branch_receipt_key
                        or header.branch_receipt_confirmation):
                    raise ValidationError(_('The submitted movement differs from the purchase line.'))
                super(Movement, existing).write({'status': 'saved'})
            return existing
        if physical < 0 and Decimal(str(self.get_balance(store.id, source_id=source.id))) + native < 0:
            raise ValidationError(_('Insufficient stock for the selected batch.'))
        href = 'native/%s/%s' % (header._name, header.id)
        Header = self.env['ab_inventory_header'].sudo()
        ledger = Header.search([('store_id', '=', store.id), ('header_ref', '=', href)], limit=1)
        if not ledger:
            ledger = Header.create({'store_id': store.id, 'header_ref': href,
                                    'model_ref': header._name, 'res_id': header.id})
        return Move.with_context(_store_native_posting=_POSTING).create({
            'source_id': source.id, 'store_id': store.id, 'qty': physical, 'native_reference_qty': float(native),
            'native_source_unit_id': unit.id, 'model_ref': model, 'res_id': rec.id, 'status': 'saved',
            'header_ref': href, 'header_id': ledger.id})


class Source(models.Model):
    _inherit = 'ab_product_source'

    def write(self, vals):
        immutable = {'product_id', 'uom_id', 'qty', 'bonus', 'exp_date', 'no_expiry', 'price', 'purchase_price',
                     'extra_discount_percentage', 'taxes_ids'}
        if immutable.intersection(vals) and 'ab_purchase_line' in self.env.registry:
            invoices = self.env['ab_purchase_line'].sudo().search([('source_id', 'in', self.ids)]).header_id
            invoices._check_store_receipt_editable()
        if immutable.intersection(vals) and self.env['ab_inventory'].sudo().search_count(
                [('source_id', 'in', self.ids), '|', ('native_source_unit_id', '!=', False),
                 '&', ('status', '=', 'saved'), ('store_id', 'in', self.env['ab_store_native_ledger'].sudo().search(
                     [('live_replica_id', '!=', False)]).store_id.ids)], limit=1):
            raise AccessError(_('Posted store movements are immutable.'))
        return super().write(vals)


class Purchase(models.Model):
    _inherit = 'ab_purchase_header'

    @api.model
    def _require_branch_connection(self, stores):
        waiting = stores.sudo().filtered(lambda store: store.active and store.allow_sale
            and not store.native_ledger_origin and not self.env['ab_inventory_process']._supports_native_stock(store.id))
        if waiting and self.env['ab_replica_db'].sudo().search_count([
                ('active', '=', True), ('allowed_sales_store_ids', 'in', waiting.ids)], limit=1):
            raise ValidationError(_('Connect the branch to central before entering a purchase for this store.'))

    @api.model_create_multi
    def create(self, vals_list):
        default = self.default_get(['store_id']).get('store_id') if any('store_id' not in v for v in vals_list) else False
        self._require_branch_connection(self.env['ab_store'].browse(
            list({v.get('store_id', default) for v in vals_list if v.get('store_id', default)})))
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('store_id'):
            self._require_branch_connection(self.env['ab_store'].browse(vals['store_id']))
        if vals.get('status') in ('pending', 'saved'):
            self._require_branch_connection(self.store_id)
        return super().write(vals)

    def btn_submit_inventory(self):
        self._require_branch_connection(self.store_id)
        return super().btn_submit_inventory()
