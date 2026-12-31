from uuid import uuid4

from odoo import _, api, fields, models
from odoo.exceptions import AccessError


class PurchaseHeader(models.Model):
    _inherit = 'ab_purchase_header'

    def apply_card_prices(self, snapshot, product_ids=()):
        self.ensure_one()
        if not product_ids:
            return super().apply_card_prices(snapshot, product_ids)
        # Retain the server's original prices. The parent rechecks this exact snapshot
        # under the invoice, source, product and unit locks before applying the change.
        preview = self.preview_card_prices()
        if preview['snapshot'] != snapshot:
            return {'stale': True}
        result = super().apply_card_prices(snapshot, product_ids)
        if result.get('stale'):
            return result

        selected = set(product_ids)
        lines = self.line_ids.sorted('id').grouped('product_id')
        changed_at = fields.Datetime.to_string(fields.Datetime.now())
        for row in preview['rows']:
            if row['product_id'] not in selected:
                continue
            product = self.env['ab_product'].browse(row['product_id'])
            if product.default_price == row['old_price']:
                continue
            sources = lines[product].source_id
            sources[:1]._append_price_event({
                'event_id': str(uuid4()),
                'invoice_id': self.id,
                'invoice_number': self.doc_code,
                'invoice_status': self.status,
                'product_id': product.id,
                'product_name': row['name'],
                'source_ids': sources.ids,
                'unit_id': product.uom_id.id,
                'unit_name': row['unit'],
                'old_price': row['old_price'],
                'new_price': product.default_price,
                'user_id': self.env.uid,
                'user_name': self.env.user.name,
                'changed_at': changed_at,
            })
        return result

    @api.model
    def purchase_price_history(self, filters=None, offset=0):
        user = self.env.user
        if not (user.has_group('ab_purchase.group_ab_purchase_manager')
                or user.has_group('ab_purchase.group_ab_purchase_data_entry')):
            raise AccessError(_('Reviewing product price updates requires Purchase Manager or Data Entry access.'))
        self.check_access('read')
        filters = filters or {}
        search = (filters.get('search') or '').strip().casefold()
        status = filters.get('status')
        start, end = filters.get('start'), filters.get('end')
        group = filters.get('group')
        labels = dict(self._fields['status']._description_selection(self.env))
        sources = self.env['ab_product_source']._batches_with_history()
        rows = []
        for source in sources:
            for event in reversed(source._price_events()):
                if status and event['invoice_status'] != status:
                    continue
                if search and not any(search in event[key].casefold() for key in (
                        'product_name', 'invoice_number', 'user_name')):
                    continue
                day = fields.Date.context_today(self, timestamp=fields.Datetime.to_datetime(event['changed_at'])).isoformat()
                if (start and day < start) or (end and day > end):
                    continue
                rows.append(dict(event, day=day, status_label=labels.get(event['invoice_status'], '')))

        # Respect both invoice and batch record rules, including for linked batches.
        invoices = self.with_context(active_test=False).search(
            fields.Domain('id', 'in', list({row['invoice_id'] for row in rows})))
        allowed = set(invoices.ids)
        rows = [row for row in rows if row['invoice_id'] in allowed]
        rows.sort(key=lambda row: row['changed_at'], reverse=True)
        if group in ('product_id', 'user_id', 'day', 'invoice_status'):
            rows.sort(key=lambda row: row[group], reverse=group == 'day')
        offset = max(0, int(offset))
        page = rows[offset:offset + 50]
        ids = {sid for row in page for sid in row['source_ids']}
        visible = set(self.env['ab_product_source'].search(fields.Domain('id', 'in', list(ids))).ids)
        for row in page:
            row['source_ids'] = [sid for sid in row['source_ids'] if sid in visible]
        return {'rows': page, 'total': len(rows), 'statuses': list(labels.items())}
