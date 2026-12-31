import json
import os
import re
import tempfile
from pathlib import Path
from threading import Lock

import httpx
from pydantic import SecretStr

from .config import Account, Settings
from .odoo import Odoo
from .telegram_setup import TelegramVerificationError, checked_response, configure


_lock = Lock()
_token_pattern = re.compile(r'[0-9]+:[A-Za-z0-9_-]{20,}\Z')


def _save(config):
    path = Path(os.environ['CRM_MESSAGING_CONFIG'])
    descriptor, temporary = tempfile.mkstemp(prefix='.config-', dir=path.parent)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, 'w') as stream:
            def reveal(value):
                if isinstance(value, SecretStr):
                    return value.get_secret_value()
                if isinstance(value, dict):
                    return {key: reveal(item) for key, item in value.items()}
                if isinstance(value, list):
                    return [reveal(item) for item in value]
                return value

            json.dump(reveal(config.model_dump(mode='python', exclude_none=True)), stream, indent=2)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        directory = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        Path(temporary).unlink(missing_ok=True)


def pair(config, store, token, client):
    if not isinstance(token, str) or not _token_pattern.fullmatch(token):
        raise TelegramVerificationError('invalid_credentials')
    response = client.post('https://api.telegram.org/bot' + token + '/getMe')
    data = checked_response(response).get('result')
    if not isinstance(data, dict) or data.get('is_bot') is not True or type(data.get('id')) is not int:
        raise TelegramVerificationError('identity_mismatch')
    bot_id = str(data['id'])
    username = data.get('username') if isinstance(data.get('username'), str) else ''
    with _lock:
        existing = [(code, account) for code, account in config.accounts.items()
                    if account.provider_account == bot_id]
        if existing:
            code, current = existing[0]
            if current.enabled:
                raise TelegramVerificationError('disable_before_rotation')
            replacement = current.model_copy(update={'token': SecretStr(token),
                                                     'enabled': False, 'sending_enabled': False})
        else:
            code = 'tg_' + bot_id
            if code in config.accounts:
                raise TelegramVerificationError('account_conflict')
            replacement = Account(provider='telegram', provider_account=bot_id,
                                  token=SecretStr(token), reception='polling',
                                  enabled=False, sending_enabled=False)
        candidate = config.model_copy(deep=True)
        candidate.accounts[code] = replacement
        Settings.model_validate(candidate.model_dump(mode='python'))
        if not existing:
            with store.connect() as conn:
                conn.execute('INSERT INTO channel_account (code,provider,identity) VALUES (?,?,?)',
                             (code, 'telegram', bot_id))
                _save(candidate)
        else:
            _save(candidate)
        if existing:
            current.token = SecretStr(token)
            current.enabled = False
            current.sending_enabled = False
        else:
            config.accounts[code] = replacement
    return {'code': code, 'bot_id': bot_id, 'username': username}


def check_identity(config, code, client):
    account = config.accounts[code]
    if not account.token or not account.token.get_secret_value():
        raise TelegramVerificationError('unpaired')
    return configure(client, account)


def check_odoo(config, code, client):
    result = Odoo(config, client).call('telegram_status', code)
    if (not isinstance(result, dict) or result.get('code') != code
            or result.get('bot_id') != config.accounts[code].provider_account
            or type(result.get('enabled')) is not bool):
        raise RuntimeError('Odoo authorization failed')
    return {'authorized': True, 'enabled': result['enabled']}


def activate(config, code, client, supervisor):
    with _lock:
        account = config.accounts[code]
        if check_identity(config, code, client)['webhook_present']:
            raise TelegramVerificationError('active_webhook')
        if not check_odoo(config, code, client)['enabled']:
            raise RuntimeError('Odoo intake is disabled')
        if account.enabled:
            return {'enabled': True}
        candidate = config.model_copy(deep=True)
        candidate.accounts[code].enabled = True
        candidate.accounts[code].reception = 'polling'
        _save(candidate)
        account.enabled = True
        account.reception = 'polling'
        if supervisor:
            supervisor.start_polling(code)
    return {'enabled': True}
