import json
import os
from pathlib import Path
from typing import Literal
from urllib.parse import parse_qs, unquote, urlsplit

from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator


class Account(BaseModel):
    model_config = ConfigDict(extra='forbid')
    provider: Literal['whatsapp', 'telegram', 'website']
    provider_account: str
    website_url: str | None = None
    website_database: str | None = None
    token: SecretStr | None = None
    odoo_key: SecretStr | None = None
    token_source: Literal['config', 'odoo'] = 'config'
    webhook_secret: SecretStr | None = None
    verify_token: SecretStr | None = None
    graph_version: str = Field(default='v26.0', pattern=r'^v[0-9]+\.0$')
    sending_enabled: bool = False
    enabled: bool = False
    location_enabled: bool = False
    replay_receipts: dict[str, str] = Field(default_factory=dict, max_length=100000)
    reception: Literal['webhook', 'polling', 'disabled'] = 'webhook'

    @model_validator(mode='before')
    @classmethod
    def reception_default(cls, values):
        if isinstance(values, dict) and 'sending_enabled' not in values:
            values = dict(values, sending_enabled=values.get('provider') == 'telegram')
        if (
            isinstance(values, dict)
            and values.get('provider') == 'whatsapp'
            and 'reception' not in values
        ):
            values = dict(values, reception='disabled')
        return values

    @model_validator(mode='after')
    def credentials(self):
        if any(len(key) != 64 or len(value) != 64 or any(c not in '0123456789abcdef' for c in key + value)
               for key, value in self.replay_receipts.items()):
            raise ValueError('Replay receipts must contain SHA-256 digests')
        if self.provider == 'website':
            from uuid import UUID
            if str(UUID(self.provider_account)) != self.provider_account:
                raise ValueError('Website source must be a UUID')
            url = urlsplit(self.website_url or '')
            if (url.scheme != 'https' or not url.hostname or url.username or url.password
                    or url.query or url.fragment or url.path not in ('', '/')
                    or not self.website_database or not self.odoo_key or not self.token
                    or self.token_source != 'config' or self.reception != 'disabled'):
                raise ValueError('Website transport requires HTTPS and dedicated credentials')
            return self
        if not self.provider_account.isascii() or not self.provider_account.isdecimal():
            raise ValueError('Invalid provider account')
        if self.provider == 'whatsapp' and self.enabled and not self.odoo_key:
            raise ValueError('Enabled WhatsApp accounts require a dedicated Odoo credential')
        if self.provider == 'whatsapp' and self.graph_version != 'v26.0':
            raise ValueError('WhatsApp requires validated Graph API version v26.0')
        if (
            self.reception == 'webhook'
            and (
                not self.webhook_secret
                or len(self.webhook_secret.get_secret_value()) < 16
            )
        ) or (
            self.token_source == 'config'
            and (not self.token or not self.token.get_secret_value())
            and (self.provider != 'telegram' or self.enabled or self.sending_enabled)
        ):
            raise ValueError('Protected provider credentials are required')
        if self.token_source == 'odoo' and (
            self.provider != 'telegram' or self.token is not None
        ):
            raise ValueError(
                'Odoo-managed Telegram tokens must not be copied into configuration'
            )
        if self.provider != 'telegram' and self.reception == 'polling':
            raise ValueError('Polling is available only for Telegram')
        if (
            self.provider == 'whatsapp'
            and self.reception == 'webhook'
            and not self.verify_token
        ):
            raise ValueError('WhatsApp verification token is required')
        if (
            self.provider == 'telegram'
            and self.token_source == 'config'
            and self.token
            and self.token.get_secret_value().split(':')[0] != self.provider_account
        ):
            raise ValueError('Telegram bot identity does not match its token')
        return self


class Settings(BaseModel):
    model_config = ConfigDict(extra='forbid')
    database_url: SecretStr
    odoo_url: str
    odoo_database: str
    odoo_key: SecretStr
    accounts: dict[str, Account]
    service: Literal['fastwhatsapp', 'fastelegram', 'fastecommerce'] | None = None
    diagnostics_token: SecretStr | None = None
    encrypted_storage_confirmed: bool = False
    sending_enabled: bool = False
    worker_idle_seconds: float = Field(default=0.25, ge=0.1, le=2.0, allow_inf_nan=False)
    website_idle_seconds: float = Field(default=0.25, ge=0.1, le=2.0, allow_inf_nan=False)
    allow_loopback_http: bool = False
    odoo_transport: Literal['json2', 'controller_v1'] = 'json2'

    @model_validator(mode='after')
    def endpoints(self):
        url = urlsplit(self.odoo_url)
        if (
            not (
                url.scheme == 'https'
                or (
                    self.allow_loopback_http
                    and url.scheme == 'http'
                    and url.hostname in ('127.0.0.1', '::1')
                )
            )
            or not url.hostname
            or url.username
            or url.password
            or url.query
            or url.fragment
            or url.path not in ('', '/')
        ):
            raise ValueError('An HTTPS Odoo origin is required')
        db = urlsplit(self.database_url.get_secret_value())
        if db.scheme == 'sqlite':
            if (
                db.netloc
                or not db.path.startswith('/')
                or db.path in ('/', '/:memory:')
                or db.fragment
            ):
                raise ValueError('An absolute local SQLite database path is required')
        elif (
            db.scheme != 'postgresql'
            or not db.path.strip('/')
            or unquote(db.path.strip('/')) == self.odoo_database
            or {'dbname', 'service'} & parse_qs(db.query).keys()
        ):
            raise ValueError('A separate PostgreSQL gateway database is required')
        expected = os.environ.get('CRM_CHANNEL_SERVICE')
        if expected and self.service != expected:
            raise ValueError('Channel service configuration mismatch')
        if self.service:
            provider = {'fastwhatsapp': 'whatsapp', 'fastelegram': 'telegram',
                        'fastecommerce': 'website'}[self.service]
            if db.scheme != 'sqlite' or (not self.accounts and self.service != 'fastelegram'):
                raise ValueError('Independent services require a local SQLite queue and accounts')
            if not self.diagnostics_token or len(self.diagnostics_token.get_secret_value()) < 32:
                raise ValueError('Independent services require a protected diagnostics token')
            if any(account.provider != provider or account.token_source != 'config'
                   for account in self.accounts.values()):
                raise ValueError('Independent services require matching locally configured provider credentials')
        identities = [
            (account.provider, account.provider_account)
            for account in self.accounts.values()
        ]
        if len(set(identities)) != len(identities):
            raise ValueError('Provider accounts must be unique')
        return self


def settings(*, load_provider_tokens=True):
    path = Path(os.environ['CRM_MESSAGING_CONFIG'])
    if path.stat().st_mode & 0o077:
        raise RuntimeError('Gateway configuration must be private (mode 0600)')
    try:
        config = Settings.model_validate(json.loads(path.read_text()))
    except (ValueError, TypeError):
        raise RuntimeError('Invalid protected gateway configuration') from None

    if load_provider_tokens and any(
        account.token_source == 'odoo' for account in config.accounts.values()
    ):
        import logging
        import httpx
        from .odoo import Odoo

        logging.getLogger('httpx').setLevel(logging.CRITICAL)
        logging.getLogger('httpcore').setLevel(logging.CRITICAL)
        try:
            with httpx.Client(timeout=20, follow_redirects=False) as client:
                load_odoo_tokens(config, Odoo(config, client))
        except Exception:
            raise RuntimeError(
                'Odoo-managed Telegram credentials are unavailable'
            ) from None
    return config


def load_odoo_tokens(config, odoo, accounts=None):
    for code, account in config.accounts.items():
        if accounts is not None and code not in accounts:
            continue
        if account.token_source != 'odoo':
            continue
        values = odoo.call('get_provider_credentials', code)
        token = values.get('token')
        if (
            values.get('provider') != 'telegram'
            or values.get('provider_account') != account.provider_account
            or not isinstance(token, str)
            or token.partition(':')[0] != account.provider_account
            or ':' not in token
        ):
            raise RuntimeError('Invalid Odoo-managed Telegram credentials')
        account.token = SecretStr(token)
