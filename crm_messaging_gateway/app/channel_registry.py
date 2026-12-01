from .storage import Store


PROVIDERS = {'fastwhatsapp': 'whatsapp', 'fastelegram': 'telegram', 'fastecommerce': 'website'}


def bindings(config, auth=None):
    accounts = {code: (account.provider, account.provider_account)
                for code, account in config.accounts.items()}
    if auth:
        for source_id, source in auth.sources.items():
            account = config.accounts.get(source.account)
            if not account or account.provider != 'whatsapp' or account.provider_account != source.sender:
                raise ValueError('Authentication source account mismatch')
            code = 'auth:' + source_id
            if code in accounts:
                raise ValueError('Authentication account namespace collision')
            accounts[code] = ('authentication', source.account)
    return accounts


def check_queue(conn, accounts):
    for table in ('incoming_event', 'outgoing_operation', 'read_receipt'):
        rows = conn.execute(f'SELECT DISTINCT account FROM {table}').fetchall()
        if any(row['account'] not in accounts for row in rows):
            raise ValueError('Queue contains an unassigned account')
    bots = {identity for provider, identity in accounts.values() if provider == 'telegram'}
    rows = conn.execute('SELECT provider_account FROM telegram_polling').fetchall()
    if any(row['provider_account'] not in bots for row in rows):
        raise ValueError('Queue contains an unassigned polling offset')


def register(config, auth=None, *, migrate=False):
    store = Store(config.database_url.get_secret_value())
    accounts = bindings(config, auth)
    if migrate:
        store.migrate()
    with store.connect(transaction=migrate) as conn:
        if migrate:
            conn.execute('CREATE TABLE IF NOT EXISTS channel_schema (version INTEGER PRIMARY KEY, service TEXT NOT NULL)')
            conn.execute('CREATE TABLE IF NOT EXISTS channel_account (code TEXT PRIMARY KEY, provider TEXT NOT NULL, identity TEXT NOT NULL)')
            conn.execute('INSERT INTO channel_schema VALUES (1,?) ON CONFLICT DO NOTHING', (config.service,))
        schema = conn.execute('SELECT version,service FROM channel_schema').fetchall()
        if schema != [{'version': 1, 'service': config.service}]:
            raise ValueError('Queue belongs to another channel or schema version')
        existing = {row['code']: (row['provider'], row['identity'])
                    for row in conn.execute('SELECT * FROM channel_account').fetchall()}
        if any(code not in accounts or accounts[code] != identity for code, identity in existing.items()):
            raise ValueError('Registered account identities are immutable; retain archived accounts')
        if migrate:
            for code, (provider, identity) in accounts.items():
                conn.execute('INSERT INTO channel_account VALUES (?,?,?) ON CONFLICT DO NOTHING',
                             (code, provider, identity))
        elif existing != accounts:
            raise ValueError('Account registry requires an explicit migration')
        check_queue(conn, accounts)
    return store
