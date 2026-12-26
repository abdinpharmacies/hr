"""Authenticated, read-only transport for Odoo records."""
from contextvars import ContextVar
from dataclasses import dataclass, field
from functools import wraps
from odoo import _
from odoo.exceptions import AccessError, UserError

_request = ContextVar('ab_branch_api_request', default=None)
STORE_UNSET = object()
_STORE_OPTIONAL = {'get_capabilities', 'get_connection_status', 'search_products'}
_ODOO_READ_METHODS = _STORE_OPTIONAL | {
    'get_operation_status', 'search_bills', 'get_bill_details', 'render_bill_print',
}
_NATIVE_V2_METHODS = {
    'get_stock_snapshot_v2', 'get_sale_options_v2', 'get_document_statuses_v2',
    'lookup_customer_v2', 'register_customer_v2', 'get_customer_registration_v2', 'prepare_stock_return',
    'submit_stock_sale', 'submit_stock_return', 'get_sales_day_v2',
}

@dataclass
class ApiRequest:
    database: str
    user_id: int
    store_id: int
    master_ids: bool = False
    operation_locks: set = field(default_factory=set)

def current_request(model):
    scope = _request.get()
    if scope and (scope.database != model.env.cr.dbname or scope.user_id != model.env.uid):
        raise AccessError(model.env._('The API SQL request belongs to another database or user.'))
    return scope


def request_store(model, required=True):
    scope = current_request(model)
    if not scope:
        raise AccessError(model.env._('An authorized API SQL request is required.'))
    store = model.env['ab_store'].browse(scope.store_id)
    if required and not store:
        raise UserError(model.env._('Select a store or configure a default sales store for this operation.'))
    return store


def api_request(method):
    @wraps(method)
    def wrapped(self, db_serial, *args, store_eplus_serial=STORE_UNSET, store_id=None, **kwargs):
        replica = self._authenticate_replica(db_serial)
        name = method.__name__
        native = name in _NATIVE_V2_METHODS
        if name not in _ODOO_READ_METHODS and not native:
            raise UserError(_('This operation is not available on branches using Odoo sales stock.'))
        if store_id is not None:
            if store_eplus_serial is not STORE_UNSET:
                raise UserError(_('Select one store identity for the branch request.'))
            if not (native or name in {'get_capabilities', 'get_connection_status'}):
                raise UserError(_('This operation is not available on branches using Odoo sales stock.'))
            store = self._resolve_store_id(replica, store_id)
            destination = {'store_id': store_id}
        elif native:
            raise UserError(_('Select one store identity for the branch request.'))
        else:
            store = self._resolve_store(replica, store_eplus_serial, required=name not in _STORE_OPTIONAL)
            destination = {'store_eplus_serial': store_eplus_serial}
        previous = current_request(self)
        master_ids = store_id is not None
        if previous:
            if previous.store_id != store.id or previous.master_ids != master_ids:
                raise AccessError(_('The SQL store does not match the authorized API store.'))
            return method(self, db_serial, *args, **destination, **kwargs)
        scope = ApiRequest(self.env.cr.dbname, self.env.uid, store.id, master_ids=master_ids)
        token = _request.set(scope)
        try:
            return method(self, db_serial, *args, **destination, **kwargs)
        finally:
            try:
                for lock in scope.operation_locks:
                    try:
                        self.env.cr.execute('SELECT pg_advisory_unlock(%s)', (lock,))
                    except Exception:
                        self.env.cr.rollback()
                        self.env.cr.execute('SELECT pg_advisory_unlock(%s)', (lock,))
            finally:
                _request.reset(token)
    return wrapped
