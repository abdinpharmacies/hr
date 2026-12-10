import hashlib
import logging

import requests

from odoo import api
from odoo.tools import SQL, config


_logger = logging.getLogger(__name__)
_MODEL = 'ab_user_replica_access'
_MISSING_MODEL = f'the model {_MODEL!r} does not exist'


def _request(connection, *, optional=False, **payload):
    response = requests.post(
        f'{connection.url}/json/2/{_MODEL}/branch_issuances',
        headers={
            'Authorization': f'Bearer {connection.key}', 'X-Odoo-Database': connection.database,
        },
        json=payload, timeout=(5, 15), allow_redirects=False,
    )
    if optional and response.status_code == 404:
        if response.json().get('message') == _MISSING_MODEL:
            return []
    if response.status_code != 200:
        raise requests.HTTPError(response=response)
    return response.json()


def _apply_issuance(env, connection, source, issuance_id, version, user_id):
    # The password and receipt commit atomically without touching the user import's cursor.
    with env.registry.cursor() as cr:
        local = api.Environment(cr, env.uid, {})
        user = local['res.users'].browse(user_id).try_lock_for_update(allow_referencing=True)
        if not user or not user.active or user.share or user.has_group('base.group_system'):
            return
        params = local['ir.config_parameter'].sudo()
        key = f'ab_odoo_replication.replica_access.{source}.{user_id}'
        applied_id, _, applied_version = params.get_param(key, '0').partition(':')
        if (issuance_id, version) <= (int(applied_id), int(applied_version or 0)):
            return
        issuance = _request(connection, issuance_id=issuance_id, submission_version=version)
        if issuance is False:  # canceled or replaced between listing and delivery
            return
        if (
            not isinstance(issuance, dict) or issuance.get('id') != issuance_id
            or issuance.get('submission_version') != version
            or issuance.get('user_id') != user_id or not isinstance(issuance.get('password'), str)
        ):
            raise ValueError('Invalid Branch issuance response')
        if issuance.get('login') != user.login:
            _logger.warning('Skipped Branch password issuance %s: user identity does not match.', issuance_id)
            return
        # Odoo intentionally returns an empty value for the ORM password field.
        # Verify against the local verifier without returning it or attempting a login.
        [(stored_password,)] = local.execute_query(SQL('SELECT password FROM res_users WHERE id = %s', user.id))
        if not stored_password or not user._crypt_context().verify(issuance['password'], stored_password):
            user._change_password(issuance['password'])
        params.set_param(key, f'{issuance_id}:{version}')


def provision_replica_users(env, connection):
    # Retain the per-Branch receipt namespace even though the serial is not sent to Central.
    try:
        serial = int(config.get('db_serial', 0) or 0)
    except (TypeError, ValueError):
        serial = 0
    source = hashlib.sha256(f'{connection.url}\n{connection.database}\n{serial}'.encode()).hexdigest()
    before_id = 0
    seen_users = set()
    while True:
        try:
            page = _request(connection, optional=not before_id, before_id=before_id)
            if not isinstance(page, list) or len(page) > 100:
                raise ValueError('Invalid Branch issuance list')
            previous = before_id
            for item in page:
                if (
                    not isinstance(item, dict) or type(item.get('id')) is not int
                    or item['id'] <= 0 or (previous and item['id'] >= previous)
                    or type(item.get('user_id')) is not int or item['user_id'] <= 6
                    or type(item.get('submission_version')) is not int or item['submission_version'] <= 0
                ):
                    raise ValueError('Invalid Branch issuance metadata')
                previous = item['id']
        except Exception as error:
            # Never log RPC bodies, exception messages, or credential values.
            status = getattr(getattr(error, 'response', None), 'status_code', None)
            _logger.warning('Optional Branch password provisioning unavailable (%s, HTTP %s).',
                            type(error).__name__, status or 'n/a')
            return
        if not page:
            return
        for item in page:
            user_id = item['user_id']
            if user_id in seen_users:
                continue
            seen_users.add(user_id)
            try:
                _apply_issuance(env, connection, source, item['id'], item['submission_version'], user_id)
            except Exception as error:
                _logger.warning('Branch password issuance %s was not applied (%s).',
                                item['id'], type(error).__name__)
        before_id = page[-1]['id']
