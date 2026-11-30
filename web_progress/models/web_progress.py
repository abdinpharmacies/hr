# Part of web_progress. See LICENSE file for full copyright and licensing details.
import logging
from time import monotonic
from uuid import uuid4

from psycopg2.errors import SerializationFailure

from odoo import api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)
_EVENT = 'web_progress.update'
_PERIOD = 5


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

    def _notify(self, code, phase, done, total, cancellable):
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
            # The partner channel can span branches/tabs. Never include caller
            # labels, source records, or business exception text in this payload.
            payload = {'code': code, 'phase': phase, 'done': done,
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
        level = logging.getLevelNamesMapping().get(str(log_level).upper(), logging.INFO)

        def notify(phase):
            nonlocal enabled
            if not enabled:
                return False
            try:
                try:
                    enabled, cancelled = self._notify(code, phase, done, total, cancellable)
                except SerializationFailure:
                    # A cancel request can race the heartbeat/terminal write.
                    enabled, cancelled = self._notify(code, phase, done, total, cancellable)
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
