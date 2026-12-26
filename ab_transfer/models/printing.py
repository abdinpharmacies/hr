from math import isfinite

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from odoo.tools.misc import format_date, format_datetime

from .workflow import _key


class TransferPrinting(models.Model):
    _inherit = 'ab_transfer_header'

    def _transfer_slip_sources(self):
        return {line.batch_reference: line.source_id for line in self.line_ids.sudo()}

    def _transfer_slip_values(self):
        self.ensure_one()
        self.check_access('read')
        sources = self._transfer_slip_sources()
        store = self.to_store_id if self.is_incoming_copy else self.from_store_id
        local_header = self._transfer_local_header(store, self.transfer_uuid)
        versions = (local_header.transfer_outbox or {}).get('batch_revisions', {})
        lines = []
        for line in self.line_ids:
            source = sources.get(line.batch_reference)
            quantity, unit = line.qty_sent, self.env._('Pieces')
            if source and source.product_id.code == line.product_code:
                if line.line_uuid in versions:
                    terms = source._stock_batch_revision(store, versions[line.line_uuid])
                    scale = terms.get('stock_reference_per_piece', terms['reference_per_piece'])
                    quantity = line.qty_sent * scale / terms['unit_factor']
                    unit = terms['unit']
                elif 'basis_box_factor' in source._fields:
                    factors = (source.basis_box_factor, source.basis_physical_per_box, source.basis_unit_factor)
                    if all(isfinite(value) and value > 0 for value in factors):
                        quantity = source._from_physical(line.qty_sent)
                        unit = source.recorded_unit_name or source.uom_id.display_name
                elif source.uom_id and source.uom_id.factor > 0:
                    scale = source.sales_reference_per_piece
                    if isfinite(scale) and scale > 0 and isfinite(source.uom_id.factor):
                        quantity = line.qty_sent * scale / source.uom_id.factor
                        unit = source.uom_id.display_name
            lines.append(dict(
                code=line.product_code,
                product=(line.product_name
                         or (source.product_id.display_name if source and source.product_id.code == line.product_code else '')
                         or line.product_code),
                batch=line.batch_reference,
                expiry=format_date(self.env, line.expiry_date) if line.expiry_date else '',
                pieces=line.qty_sent, quantity=quantity, unit=unit,
            ))
        date = self.dispatched_at or self.create_date
        timezone = self.env.context.get('tz') or self.env.user.tz or 'UTC'
        return dict(
            number=self.name, date=format_datetime(self.env, date, tz=timezone) if date else '',
            sender=self.from_store_id.display_name, destination=self.to_store_id.display_name,
            status=dict(self._fields['status']._description_selection(self.env)).get(self.status, ''),
            received=format_datetime(self.env, self.received_at, tz=timezone) if self.received_at else '',
            description=self.description, lines=lines, total_pieces=sum(line['pieces'] for line in lines),
            lang=self.env.lang or 'en_US',
            direction=self.env['res.lang']._get_data(code=self.env.lang or 'en_US').direction or 'ltr',
        )

    @api.model
    def transfer_slip_html(self, store_id, key, session_token=False):
        store, rights = self._transfer_scope(store_id, session_token)
        if not rights.get('transfer'):
            raise AccessError(self.env._('Transfer access is required.'))
        key = _key(key)
        domain = (fields.Domain('transfer_uuid', '=', key)
                  & fields.Domain('company_id', '=', store.company_id.id)
                  & (fields.Domain('from_store_id', '=', store.id) | fields.Domain('to_store_id', '=', store.id)))
        doc = self._transfer_local(self._name).search(domain, limit=1)
        if doc:
            slip = doc._transfer_slip_values()
        else:
            row = self._transfer_rpc('transfer_status', store, key=key, include_slip=True,
                                     context={'lang': self.env.lang or 'en_US', 'tz': self.env.user.tz or 'UTC'})
            if row.get('key') != key or row.get('to') != store.code:
                raise AccessError(self.env._('Stock transfer is not available to this store.'))
            slip = row.get('slip')
            if not slip:
                raise UserError(self.env._('Upgrade the Central transfer module to print this incoming transfer.'))
        return str(self.env['ir.qweb']._render('ab_transfer.transfer_slip_print', {'slip': slip}))
