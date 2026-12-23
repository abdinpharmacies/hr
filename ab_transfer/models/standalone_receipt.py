from uuid import NAMESPACE_URL, uuid5

from odoo import api, models
from odoo.exceptions import AccessError, LockError, UserError, ValidationError

from odoo.addons.ab_inventory.models.ab_inventory import stock_piece_payload, stock_piece_quantity

from .workflow import STANDALONE_RECEIPT_PREFIX, _positive


class StandalonePendingReceipt(models.Model):
    _inherit = 'ab_transfer_header'

    @api.model
    def _standalone_receipts(self, store):
        return self._transfer_local('ab_inventory_header').search([
            ('store_id', '=', store.id), ('transfer_queued', '=', True),
            ('header_ref', '=like', STANDALONE_RECEIPT_PREFIX + '%'),
        ])

    @api.model
    def _pending_inventory_rows(self, store, rights):
        queued = self._standalone_receipts(store) if rights.get('receive') else self.env['ab_inventory_header']
        try:
            result = self._transfer_rpc('pending_store_inventory', store, receipt_view=True,
                                        include_registrations=True)
        except (AccessError, UserError):
            if not queued:
                raise
            result = {'rows': []}
        rows = {(row['header_id'], bool(row.get('revision')), bool(row.get('registration'))): row
                for row in result['rows']}
        for header in queued:
            row = header.transfer_outbox['display']
            rows[row['header_id'], True, bool(row.get('registration'))] = row
        return sorted(rows.values(), key=lambda row: (
            not row['header_id'], row['header_id'], bool(row.get('revision')), bool(row.get('registration')),
        ))

    @api.model
    def receive_standalone_pending_stock(self, store_id, header_id, revision, session_token=False, registration=False):
        store, rights = self._transfer_scope(store_id, session_token)
        if not rights.get('receive'):
            raise AccessError(self.env._('This transfer action is not permitted.'))
        if (type(registration) is not bool or not _positive(header_id)
                or not isinstance(revision, str) or len(revision) != 64
                or any(char not in '0123456789abcdef' for char in revision)):
            raise ValidationError(self.env._('Invalid pending stock request.'))
        cache = self.env['ab_sales_inventory']
        store = cache._sales_stock_scope(store)
        destination = cache._offline_destination()
        key = str(uuid5(NAMESPACE_URL, f'ab-standalone-pending:{destination}:{store.code}:{header_id}:{revision}'))
        expected = dict(store=store.code, header_id=header_id, revision=revision)
        mode = {'registration': True} if registration else {}
        expected.update(mode)
        store._sales_ledger_lock()
        header = self._transfer_local_header(store, key)
        if header and bool(header.transfer_outbox['display'].get('registration')) != registration:
            raise self._standalone_ack_error()
        if not header:
            if self._standalone_receipts(store).filtered(lambda row: row.res_id == header_id
                    and bool(row.transfer_outbox['display'].get('registration')) == registration):
                return {'state': 'queued'}
            snapshot = self._transfer_rpc('standalone_pending_receipt_snapshot', store,
                                          header_id=header_id, revision=revision, **mode)
            if (any(snapshot.get(name) != value for name, value in expected.items())
                    or bool(snapshot.get('registration')) != registration):
                raise self._standalone_ack_error()
            if snapshot.get('state') == 'changed':
                return {'state': 'changed'}
            if snapshot.get('state') != 'pending' or snapshot.get('key') != str(header_id):
                raise self._standalone_ack_error()
            lines = snapshot.get('lines')
            if not isinstance(lines, list) or not lines:
                raise self._standalone_ack_error()
            ledger = self._transfer_local('ab_inventory')
            moves, metadata = {}, []
            for line in lines:
                if (not isinstance(line, dict) or not _positive(line.get('movement'))
                        or line['movement'] in moves or not _positive(line.get('batch'))):
                    raise self._standalone_ack_error()
                try:
                    pieces = stock_piece_quantity(line.get('pieces'))
                except ValueError:
                    raise self._standalone_ack_error() from None
                if ((pieces != 0 if registration else pieces <= 0)
                        or (pieces != pieces.to_integral_value() and not ledger._fractional_quantity_reports_ready())):
                    raise ValidationError(self.env._('Invalid pending stock request.'))
                moves[line['movement']] = dict(batch=line['batch'], pieces=stock_piece_payload(pieces))
                # The shared batch importer validates metadata, not movement quantities.
                # Its receipt input only accepts whole pieces. Ledger quantities remain exact.
                metadata.append(dict(line, pieces=1))
            sources = self.env['ab_product_source']._import_receipt_batches(store, str(header_id), metadata, snapshot)
            reference = snapshot.get('reference')
            display_lines = snapshot.get('display_lines', [])
            if (reference is not False and not isinstance(reference, str)) or not isinstance(display_lines, list):
                raise self._standalone_ack_error()
            display = dict(header_id=header_id, revision=revision, reference=reference,
                           queued=True, lines=display_lines, **mode)
            header = self._transfer_local('ab_inventory_header').create(dict(
                store_id=store.id, res_id=header_id, transfer_key=key, sales_operation_id=key,
                header_ref=STANDALONE_RECEIPT_PREFIX + key, transfer_queued=True,
                transfer_outbox=dict(destination=destination, event=dict(header_id=header_id, revision=revision,
                                      operator=rights.get('receiver') or self.env.user.display_name, **mode), display=display,
                                     lines=[dict(move, movement=movement, source=sources[move['batch']].id)
                                            for movement, move in moves.items()]),
            ))
            # Keep the exact request if Central commits but the response or local posting fails.
            self.env.cr.commit()
        try:
            with self.env.cr.savepoint():
                return self._deliver_standalone_receipt(header, store, expected, destination)
        except (AccessError, LockError, UserError, ValidationError):
            return {'state': 'queued'}

    @api.model
    def _standalone_ack_error(self):
        return ValidationError(self.env._('Invalid transfer acknowledgement. Retry the original request.'))

    @api.model
    def _deliver_standalone_receipt(self, header, store, expected, destination):
        store._sales_ledger_lock()
        header.invalidate_recordset()
        queue = header.transfer_outbox
        if (not header.header_ref.startswith(STANDALONE_RECEIPT_PREFIX) or header.store_id != store
                or queue['destination'] != destination):
            raise self._standalone_ack_error()
        if not header.transfer_queued:
            return {'state': queue['state']}
        result = self._transfer_rpc('receive_standalone_pending_stock', store, **queue['event'])
        state = result.get('state')
        if (state not in ('changed', 'saved') or any(result.get(k) != v for k, v in expected.items())
                or bool(result.get('registration')) != bool(queue['display'].get('registration'))):
            raise self._standalone_ack_error()
        if state == 'saved':
            self._transfer_local('ab_inventory').create([
                dict(header_id=header.id, header_ref=header.header_ref, store_id=store.id,
                     status='saved', model_ref='ab_inventory', source_id=line['source'],
                     qty=line['pieces'], res_id=line['movement'])
                for line in queue['lines']
            ])
        header.write(dict(transfer_queued=False, transfer_outbox=dict(queue, state=state)))
        return {'state': state}
