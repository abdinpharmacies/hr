import hashlib
import time
from contextlib import contextmanager

from odoo import api, fields, models

from .eta_sync import EtaRequestDeferred, eta_task_lock


ETA_DETAIL_REQUEST_INTERVAL = 0.55


class EtaConnectionState(models.Model):
    _name = 'ab_tax_eta_archive_connection_state'
    _description = 'ETA Connection State'
    _rec_name = 'key'
    _log_access = False

    key = fields.Char(required=True, readonly=True)
    access_tokens = fields.Json(copy=False, readonly=True,
                                groups='ab_tax_eta_archive.group_eta_manager')
    next_request_at = fields.Float(copy=False, readonly=True)

    _unique_key = models.Constraint('UNIQUE(key)', 'ETA connection state must be unique.')

    def _state_key(self, purpose):
        identity = self.env.context['eta_connection_identity']
        return hashlib.sha256(f'{identity}:{purpose}'.encode()).hexdigest()

    @contextmanager
    def _state_transaction(self, purpose, *, wait=False):
        # Authentication and each rate-limited API have separate state. Use a
        # short independent transaction so a failed business page cannot undo
        # a token or rate reservation, or hold the archive configuration locked.
        key = self._state_key(purpose)
        lock_id = int.from_bytes(bytes.fromhex(key[:8]), 'big', signed=True)
        with eta_task_lock(self.env, lock_id, namespace=0x455443, wait=wait) as acquired:
            if not acquired:
                raise EtaRequestDeferred(delay=1)
            with self.env.registry.cursor() as cr:
                state_model = api.Environment(cr, self.env.uid, {}, self.env.su)[self._name]
                state = state_model.search([('key', '=', key)], limit=1)
                if not state:
                    state = state_model.create({'key': key})
                yield state

    def _next_request_at(self, endpoint):
        # A fresh cursor sees reservations committed by another worker even
        # when the caller's business transaction has an older snapshot.
        key = self._state_key(endpoint)
        with self.env.registry.cursor() as cr:
            state_model = api.Environment(cr, self.env.uid, {}, self.env.su)[self._name]
            state = state_model.search([('key', '=', key)], limit=1)
            return state.next_request_at if state else 0

    def _reserve_detail_request(self, endpoint, deadline):
        with self._state_transaction(endpoint, wait=True) as state:
            now = time.time()
            wait = max(0, state.next_request_at - now)
            if time.monotonic() + wait + 1 >= deadline:
                raise EtaRequestDeferred(delay=wait)
            state.next_request_at = now + wait + ETA_DETAIL_REQUEST_INTERVAL
        if wait:
            time.sleep(wait)

    def _defer_detail_requests(self, endpoint, delay):
        with self._state_transaction(endpoint, wait=True) as state:
            state.next_request_at = max(state.next_request_at, time.time() + delay)
