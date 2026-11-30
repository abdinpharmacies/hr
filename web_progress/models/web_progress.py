# Part of web_progress. See LICENSE file for full copyright and licensing details.
import logging
import re
from time import monotonic
from uuid import uuid4

from psycopg2.errors import SerializationFailure

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.http import request

_logger = logging.getLogger(__name__)
_EVENT = 'web_progress.update'
_PERIOD = 5
_PART_TITLES = {
    'Products': 'products', 'Suppliers': 'suppliers', 'Customers': 'customers',
    'Costcenters': 'costcenters', 'barcodes': 'barcodes', 'purchase': 'purchases',
    'purchase line': 'purchase_lines', 'purchase return line': 'return_lines',
}
_FIXED_TITLES = {
    'In Progress ...': 'payroll', 'Action in progress..': 'payroll',
    'Rechecking Balances ...': 'balances', 'Looping Notices ...': 'notices',
    'Looping Purchases ...': 'purchase_records', 'Get Tax Invoices PDF': 'tax_pdfs',
    'Push invoices..........': 'tax_invoices', 'Submit PURCHASES In Inventory': 'submit_purchases',
    'Submit NOTICES In Inventory': 'submit_notices',
    'Pull Sales From Local Server': 'pull_sales', 'Push Sales Into Odoo Server': 'push_sales',
    'Pull Trans From Local Server': 'transactions',
}


def _display_metadata(msg, context, uid):
    metadata = {}
    if isinstance(msg, str):
        part = re.fullmatch(r'Replicating ([A-Za-z ]{1,32}) Part ([1-9][0-9]{0,8})', msg)
        if part and part[1] in _PART_TITLES:
            metadata.update(title=_PART_TITLES[part[1]], part=int(part[2]))
        elif msg in _FIXED_TITLES:
            metadata['title'] = _FIXED_TITLES[msg]
    token = context.get('web_progress_request')
    # A queued job can inherit context. Only echo a token from the active
    # interactive request, and only while the execution identity still matches.
    if (isinstance(token, str) and re.fullmatch(r'[a-f0-9]{32}', token)
            and request and request.httprequest.path == '/web/action/run'
            and request.session.uid == uid):
        metadata['request'] = token
    return metadata


class CancelledProgress(UserError):
    pass


class WebProgress(models.TransientModel):
    _name = 'web.progress'
    _description = 'Operation Progress'

    code = fields.Char('Code', required=True, index=True)
    cancellable = fields.Boolean('Cancellable')
    state = fields.Selection([
        ('ongoing', 'Ongoing'), ('done', 'Done'), ('cancel', 'Cancelled'),
    ], 'State')

    @api.model
    def cancel_progress(self, code):
        """Only the authenticated owner can request a stop, even for admins."""
        if not isinstance(code, str) or len(code) != 32 or not self.env.user._is_internal():
            return False
        operation = self.search([
            ('code', '=', code), ('create_uid', '=', self.env.uid),
            ('state', '=', 'ongoing'), ('cancellable', '=', True),
        ], limit=1)
        if not operation:
            return False
        operation.sudo().write({'state': 'cancel'})
        return True

    def _notify(self, code, phase, done, total, cancellable, metadata):
        # This environment owns only progress state and the bus transaction.
        # Never flush, invalidate, or commit the business cursor here.
        with self.env.registry.cursor() as cr:
            env = api.Environment(cr, self.env.uid, {})
            if not env.user._is_internal():
                return False, False
            operations = env[self._name].sudo()
            if phase == 'start':
                operation = operations.create({
                    'code': code, 'state': 'ongoing', 'cancellable': cancellable,
                })
                metadata['owner'] = operation.create_uid.name
            else:
                operation = operations.search([
                    ('code', '=', code), ('create_uid', '=', env.uid),
                ], limit=1)
                if not operation:
                    return False, False
            cancelled = operation.state == 'cancel'
            if cancelled:
                phase = 'cancel'
            elif phase in ('end', 'close'):
                operation.state = 'done'
            elif phase == 'update':
                # Keep long-running operations alive for transient vacuum.
                operation.write({'state': 'ongoing'})
            # Repeat safe metadata so late subscribers can render a heartbeat.
            payload = {**metadata, 'code': code, 'phase': phase, 'done': done,
                       'total': total, 'cancellable': cancellable}
            if cancelled:
                # The cancellation request is already committed. Even failure
                # of the bus postcommit callback must not suppress the stop.
                try:
                    env.user.partner_id._bus_send(_EVENT, payload)
                    cr.commit()
                except Exception:
                    cr.rollback()
                    _logger.warning('Could not deliver cancellation for %s', code, exc_info=True)
                return False, True
            env.user.partner_id._bus_send(_EVENT, payload)
        return True, cancelled

    def _iterate(self, data, msg, total, cancellable, log_level):
        code = uuid4().hex
        if total is None:
            try:
                total = len(data)
            except (TypeError, OverflowError):
                pass
        enabled = True
        done = 0
        metadata = _display_metadata(msg, self.env.context, self.env.uid)
        level = logging.getLevelName(str(log_level).upper())
        if not isinstance(level, int):
            level = logging.INFO

        def notify(phase):
            nonlocal enabled
            if not enabled:
                return False
            try:
                try:
                    enabled, cancelled = self._notify(code, phase, done, total, cancellable, metadata)
                except SerializationFailure:
                    # A cancel request can race the heartbeat/terminal write.
                    enabled, cancelled = self._notify(code, phase, done, total, cancellable, metadata)
            except Exception:
                enabled = False
                _logger.warning('Disabling progress delivery for %s', code, exc_info=True)
                return False
            _logger.log(level, 'Progress %s %s: %s (%s/%s)', code, phase, msg, done, total)
            return cancelled

        notify('start')
        deadline = monotonic() + _PERIOD
        try:
            for item in data:
                yield item
                done += 1
                if enabled and monotonic() >= deadline:
                    if notify('update'):
                        raise CancelledProgress(self.env._('Operation cancelled.'))
                    deadline = monotonic() + _PERIOD
        except BaseException:
            # Includes GeneratorExit when a consumer breaks or unwinds.
            notify('close')
            raise
        if notify('end'):
            raise CancelledProgress(self.env._('Operation cancelled.'))
