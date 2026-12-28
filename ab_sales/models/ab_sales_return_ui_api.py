from collections import defaultdict
from decimal import Decimal
from math import isfinite
from uuid import UUID

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ConcurrencyError, UserError, ValidationError
from odoo.tools import SQL
from odoo.tools.float_utils import float_round


_RETURN_TOKEN_LOCK_NAMESPACE = 19419021


class AbSalesReturnUiApi(models.TransientModel):
    _name = "ab_sales_return_ui_api"
    _description = "Sales Return UI API"

    create_date = fields.Datetime(readonly=True)

    @api.model
    def _get_return_header(self, return_header_id):
        header = self.env["ab_sales_return_header"].browse(int(return_header_id or 0)).exists()
        if not header:
            raise UserError(_("Sales return was not found."))
        header.check_access("read")
        header._check_return_store()
        return header

    @api.model
    def _get_sale_header(self, sale_header_id):
        header = self.env["ab_sales_header"].browse(int(sale_header_id or 0)).exists()
        if not header:
            raise UserError(_("Sales bill was not found."))
        return header

    @api.model
    def _status_label(self, status):
        selection = dict(self.env["ab_sales_return_header"]._fields["status"]._description_selection(self.env))
        return selection.get(status, status or "")

    @api.model
    def _status_class(self, status):
        if status == "saved":
            return "text-bg-success"
        if status == "rejected":
            return "text-bg-danger"
        if status in ("pending", "unknown"):
            return "text-bg-warning"
        return "text-bg-info"

    @api.model
    def _serialize_line(self, line):
        return {
            "id": line.id,
            "product_name": line.product_id.display_name or "",
            "item_id": line.product_id.code or "",
            "qty_str": line.qty_str or "0",
            "qty": float(line.qty or 0.0),
            "qty_sold": float(line.qty_sold or 0.0),
            "max_returnable_qty": float(line.max_returnable_qty or 0.0),
            "sell_price": float(line.sell_price or 0.0),
            "line_value": float(line.line_value or 0.0),
            "uom_id": line.uom_id.id if line.uom_id else False,
            "uom_name": line.uom_id.display_name or "",
            "sold_without_balance": bool(line.itm_nexist),
            "batch_reference": line.sudo().sales_return_source_id.res_id if line.sales_return_source_id else False,
            "batch_expiry": fields.Date.to_string(line.sudo().sales_return_source_id.exp_date) if line.sales_return_source_id else False,
        }

    @api.model
    def _serialize_header(self, header):
        header.ensure_one()
        return {
            "id": header.id,
            "store_id": header.store_id.id if header.store_id else False,
            "store_name": header.store_id.display_name or "",
            "origin_header_id": int(header.origin_header_id or 0),
            "status": header.status or "",
            "status_label": self._status_label(header.status),
            "status_class": self._status_class(header.status),
            "notes": header.notes or "",
            "total_return_qty": float(header.total_return_qty or 0.0),
            "total_return_value": header.posted_refund_amount if header.posted_at else header.total_return_value,
            "total_sales_net": float(header.total_sales_net or 0.0),
            "sales_return_id": int(header.sales_return_id or 0),
            "f_transaction_id": int(header.f_transaction_id or 0),
            "push_message": header.push_message or "",
            "lines": [self._serialize_line(line) for line in header.line_ids],
        }

    @api.model
    def _open_from_bill_wizard(self, sale):
        return self.open_from_sale_header(sale.id)

    @api.model
    def _action_payload(self, return_header_id=False, *, sale=None):
        record_ids = [int(return_header_id)] if return_header_id else []
        return {
            "type": "ir.actions.client",
            "tag": "ab_sales.return_ui",
            "name": _("Sales Return"),
            "target": "new",
            "context": {
                **self.env.context,
                "active_id": record_ids[0] if record_ids else False,
                "active_ids": record_ids,
                "dialog_size": "large",
            },
            "params": ({"sale_header_id": sale.id, "store_id": sale.store_id.id} if sale
                       else {"return_header_id": int(return_header_id)}),
        }

    @api.model
    def open_from_sale_header(self, sale_header_id, **kwargs):
        return self._get_sale_header(sale_header_id).action_open_sales_return()

    @api.model
    def get_state(self, return_header_id, **kwargs):
        header = self._get_return_header(return_header_id)
        return self._serialize_header(header)

    @api.model
    def _authorize_browser_return(self, sale, session_token, *, submit=False):
        # The employee addon supplies the PIN session and role checks.
        raise AccessError(self.env._('Employee login is required.'))

    @api.model
    def _browser_return_sale(self, sale_header_id):
        if type(sale_header_id) is not int or not 0 < sale_header_id < 2**31:
            raise UserError(self.env._('Sales bill was not found.'))
        sale = self._get_sale_header(sale_header_id)
        sale.check_access('read')
        self.env['ab_sales_inventory']._sales_stock_scope(sale.store_id)
        return sale

    @api.model
    def _return_posted_quantities(self, previous):
        quantities = defaultdict(Decimal)
        for header in previous:
            for line in header._posted_return_lines():
                quantities[line['original_line']] += Decimal(str(line['qty'])) * Decimal(str(line['factor']))
        return quantities

    @api.model
    def _remaining_source_qty(self, sold, factor, prior):
        remaining = Decimal(str(sold.qty)) * Decimal(str(factor)) - prior
        return float(max(Decimal(0), remaining) / Decimal(str(factor)))

    @api.model
    @api.readonly
    def draft_preview(self, sale_header_id, session_token=False):
        sale = self._browser_return_sale(sale_header_id)
        employee, can_submit = self._authorize_browser_return(sale, session_token)
        sale._check_sales_return_source(check_window=False)
        Return = self.env['ab_sales_return_header']
        issued, previous = Return._sales_return_batch_evidence(sale)
        batches = Return._sales_return_batches_by_line(issued, sale)
        revisions = Return._return_batch_versions(sale, issued)
        returned = self._return_posted_quantities(previous)
        outstanding = sale.sudo().without_stock_json or {}
        sale_lines = sale.line_ids.sudo()
        by_category = defaultdict(list)
        units = self.env['ab_product_uom'].search([
            ('category_id', 'in', sale_lines.product_id.uom_category_id.ids), ('factor', '>', 0),
        ], order='factor, id')
        for unit in units:
            by_category[unit.category_id.id].append({'id': unit.id, 'name': unit.display_name, 'factor': unit.factor})
        lines = []
        for line in sale_lines:
            facts = line.stock_evidence_json
            if not facts or not facts.get('factor') or 'price' not in facts or not by_category[line.product_id.uom_category_id.id]:
                raise ValidationError(self.env._('The original sale has no verified stock history.'))
            factor = facts['factor']
            options = by_category[line.product_id.uom_category_id.id]
            default_unit = next((unit for unit in options if unit['id'] == line.uom_id.id), options[0])
            lines.append({
                'id': line.id, 'product_name': line.product_id.display_name, 'item_id': line.product_id.code or 0,
                'source_factor': factor, 'source_price': facts['price'], 'source_qty_sold': line.qty,
                'source_max_qty': self._remaining_source_qty(line, factor, returned[line.id]),
                'uom_id': default_unit['id'], 'uom_options': options,
                'return_batches': [dict(id=source.id, reference=source.res_id,
                                       expiry=fields.Date.to_string(source.exp_date))
                                   for source in batches.get(line.id, ())],
                'unfulfilled': bool(outstanding.get(str(line.id))),
                'sold_without_balance': bool(outstanding.get(str(line.id))),
            })
        expanded = []
        for row in lines:
            row['original_line_id'] = row['id']
            sold = sale_lines.browse(row['id'])
            if (sold.stock_evidence_json or {}).get('group'):
                expanded.append(row)
                continue
            factor = row['source_factor']
            for source in batches.get(sold.id, ()):
                version = revisions.get((sold.id, source.id), 1)
                terms = source._stock_batch_revision(sale.store_id, version)
                quantity = float(issued.get((sold.id, source.id), 0)) * terms['reference_per_piece'] / factor
                if quantity > 0:
                    expanded.append(dict(
                        row, id=f"{sold.id}:{source.id}", fixed_batch_id=source.id,
                        batch_reference=source.res_id, batch_expiry=fields.Date.to_string(source.exp_date),
                        source_max_qty=min(row['source_max_qty'], quantity),
                        unfulfilled=False, sold_without_balance=False,
                    ))
            missing = float(outstanding.get(str(sold.id), {}).get('qty', 0)) / factor
            if missing > 0:
                expanded.append(dict(
                    row, id=f"{sold.id}:financial", fixed_batch_id=False,
                    source_max_qty=min(row['source_max_qty'], missing),
                    unfulfilled=True, sold_without_balance=True,
                ))
        lines = expanded
        return {
            'origin_header_id': sale.id, 'store_id': sale.store_id.id, 'store_name': sale.store_id.display_name,
            'draft_scope': f'{self.env.cr.dbname}:{self.env.uid}:{employee.id}:{sale.store_id.id}:{sale.id}',
            'status': 'draft', 'status_label': self.env._('Draft'), 'status_class': 'text-bg-info',
            'can_set_pending': can_submit, 'lines': lines,
            'reprice_promotion': Return._stock_return_has_promotion(sale),
            'reprice_contract': bool(getattr(sale.sudo(), 'contract_id', False)),
            'total_sales_net': sale.posted_net_amount, 'total_sales_gross': sale.posted_gross_amount,
            'remaining_refund': max(0, sale.posted_net_amount - sum(previous.mapped('posted_refund_amount'))),
        }

    @api.model
    @api.readonly
    def draft_refund_preview(self, sale_header_id, lines, session_token=False):
        sale = self._browser_return_sale(sale_header_id)
        self._authorize_browser_return(sale, session_token)
        sale._check_sales_return_source(check_window=False)
        Return = self.env['ab_sales_return_header']
        previous = Return._posted_returns_for_sale(sale)
        values = [command[2] for command in self._browser_return_lines(sale, lines, previous)]
        units = self.env['ab_product_uom'].browse({line['uom_id'] for line in values})
        factors = {unit.id: Decimal(str(unit.factor)) for unit in units}
        requested = defaultdict(Decimal)
        for line in values:
            requested[line['sale_line_id']] += Decimal(line['qty_str']) * factors[line['uom_id']]
        return Return._stock_return_refund(sale, previous, self._return_posted_quantities(previous), requested)

    @api.model
    def _return_token(self, token):
        if not isinstance(token, str) or len(token) != 36:
            raise UserError(self.env._('Invalid return draft.'))
        try:
            if str(UUID(token)) == token:
                return token
        except ValueError:
            pass
        raise UserError(self.env._('Invalid return draft.'))

    @api.model
    def _try_return_token_lock(self, token):
        self.env.cr.execute(SQL('SELECT pg_try_advisory_xact_lock(hashtextextended(%s, %s))',
                                token, _RETURN_TOKEN_LOCK_NAMESPACE))
        return self.env.cr.fetchone()[0]

    @api.model
    def _return_for_token(self, sale, token):
        domain = fields.Domain('return_client_token', '=', token)
        Return = self.env['ab_sales_return_header'].sudo()
        prior = Return.search(domain, limit=1)
        if not prior:
            # A prior request can commit after this request's snapshot began.
            with self.env.registry.cursor(readonly=True) as cr:
                prior_id = Return.with_env(self.env(cr=cr)).sudo().search(domain, limit=1).id
            if prior_id:
                raise ConcurrencyError('Return committed during token lookup')
            return self.env['ab_sales_return_header']
        if prior.origin_header_id != sale.id or prior.store_id != sale.store_id or prior.create_uid.id != self.env.uid:
            raise AccessError(self.env._('Return invoice does not match the store.'))
        if not prior.posted_at or prior.status not in ('pending', 'saved'):
            raise UserError(self.env._('Invalid return draft.'))
        return self._get_return_header(prior.id)

    @api.model
    def check_return(self, sale_header_id, token, session_token=False):
        sale = self._browser_return_sale(sale_header_id)
        self._authorize_browser_return(sale, session_token)
        token = self._return_token(token)
        if not self._try_return_token_lock(token):
            return {'state': 'in_progress'}
        prior = self._return_for_token(sale, token)
        return {'state': 'found', 'return': self._serialize_header(prior)} if prior else {'state': 'missing'}

    @api.model
    def _browser_return_lines(self, sale, lines, previous):
        if not isinstance(lines, list) or not 0 < len(lines) <= 250:
            raise ValidationError(self.env._('Select positive quantities on a draft stock return.'))
        originals = {line.id: line for line in sale.line_ids.sudo()}
        units = {unit.id: unit for unit in self.env['ab_product_uom'].search([
            ('category_id', 'in', sale.line_ids.product_id.uom_category_id.ids), ('factor', '>', 0),
        ])}
        prior = self._return_posted_quantities(previous)
        seen = set()
        commands = []
        for row in lines:
            if (not isinstance(row, dict) or set(row) != {'line_id', 'uom_id', 'qty', 'batch_id'}
                    or type(row['line_id']) is not int or type(row['uom_id']) is not int
                    or (row['batch_id'] is not False and (type(row['batch_id']) is not int
                                                         or not 0 < row['batch_id'] < 2**31))):
                raise ValidationError(self.env._('Invalid return draft.'))
            sold, unit, qty = originals.get(row['line_id']), units.get(row['uom_id']), row['qty']
            if not sold or not unit or unit.category_id != sold.product_id.uom_category_id or (sold.id,row['batch_id']) in seen:
                raise ValidationError(self.env._('Invalid return draft.'))
            if type(qty) not in (float, int) or not 0 < qty <= 10**12 or not isfinite(qty):
                raise ValidationError(self.env._('Select positive quantities on a draft stock return.'))
            qty = float_round(qty, precision_digits=4)
            if qty <= 0:
                raise ValidationError(self.env._('Select positive quantities on a draft stock return.'))
            facts = sold.stock_evidence_json
            if not facts or not facts.get('factor') or 'price' not in facts:
                raise ValidationError(self.env._('The original sale has no verified stock history.'))
            factor = facts['factor']
            ratio = factor / unit.factor
            remaining = self._remaining_source_qty(sold, factor, prior[sold.id])
            requested = Decimal(str(qty)) * Decimal(str(unit.factor))
            if requested > Decimal(str(remaining)) * Decimal(str(factor)) + Decimal('0.000001'):
                raise ValidationError(self.env._('Return quantity exceeds max returnable quantity.'))
            if facts.get('group'):
                if row['batch_id'] is not False:
                    raise ValidationError(self.env._('Invalid return draft.'))
            elif row['batch_id'] is False:
                unfulfilled = Decimal(str((sale.sudo().without_stock_json or {}).get(str(sold.id), {}).get('qty', 0)))
                if requested > unfulfilled + Decimal('0.000001'):
                    raise ValidationError(self.env._('Invalid return draft.'))
            prior[sold.id] += requested
            seen.add((sold.id, row['batch_id']))
            commands.append(fields.Command.create({
                'sale_line_id': sold.id, 'product_id': sold.product_id.id, 'uom_id': unit.id,
                'source_uom_factor': factor, 'qty_str': f'{qty:.4f}', 'qty_sold': sold.qty * ratio,
                'qty_sold_source': sold.qty, 'max_returnable_qty': remaining * ratio,
                'max_returnable_source': remaining, 'sell_price': facts['price'] / ratio,
                'sales_return_source_id': row['batch_id'],
            }))
        return commands

    @api.model
    def submit_return(self, sale_header_id, token, lines, notes='', session_token=False):
        sale = self._browser_return_sale(sale_header_id)
        self._authorize_browser_return(sale, session_token, submit=True)
        token = self._return_token(token)
        if not self._try_return_token_lock(token):
            return {'state': 'in_progress'}
        prior = self._return_for_token(sale, token)
        if prior:
            return {'state': 'found', 'return': self._serialize_header(prior)}
        if not isinstance(notes, str) or len(notes) > 4000:
            raise ValidationError(self.env._('Invalid return draft.'))
        sale.sudo()._lock_for_push()
        sale.invalidate_recordset()
        sale._check_sales_return_source()
        store = sale.store_id
        store._sales_ledger_lock()
        store._pin_record_sync_destination()
        auth = self.env['ab_sales_inventory']._employee_stock_context(store, 'return')
        Return = self.env['ab_sales_return_header'].with_context(**auth)._return_records()
        issued, previous = Return._sales_return_batch_evidence(sale)
        values = self._browser_return_lines(sale, lines, previous)
        with self.env.cr.savepoint():
            header = Return.create({
                'origin_header_id': sale.id, 'store_id': store.id, 'status': 'pending',
                'return_client_token': token, 'notes': notes.strip(), 'line_ids': values,
                'total_sales_net': sale.posted_net_amount,
            })
            # Stock, the return, and queued delivery commit together.
            header._post_sales_stock_return(sale, issued, previous)
        return {'state': 'found', 'return': self._serialize_header(header)}

    # Old assets must not create, edit, post, or delete a server draft.
    @api.model
    def save_notes(self, return_header_id, *args, **kwargs):
        self.env['ab_sales_return_header']._check_return_edit()

    update_line = reload_lines = clear_lines = total_return_invoice = set_pending = save_notes

    @api.model
    def abandon_return(self, return_header_id, **kwargs):
        return {'deleted': False}
