"""Import one BConnect cash-and-treasury snapshot as a normal Branch opening."""
from collections import Counter
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from hashlib import sha256
from inspect import getsource
import json
import os
import shlex
import subprocess
import sys

from migrate_inventory_central import (
    BRANCH_CONFIG, DATA_ROOT, SSH, MigrationError, create_once, odoo_shell, positive_int, source_cursor,
)


QUERY = '''
SELECT fcs_id, fcs_code, fcs_name_ar, fcs_current_balance, fcs_type
FROM F_Cash_Store
WHERE fcs_type IN (1, 2) AND fcs_active = 1
'''
ACCOUNT_CODES = {1: 'cash', 2: 'treasury'}


class OpeningConnectionError(MigrationError):
    def __init__(self, message, *, uncertain=False):
        super().__init__(message)
        self.uncertain = uncertain


def checked_balances(rows):
    # The SQL filter matches both numeric and text columns; ODBC can return '1' and '2' as strings.
    try:
        kinds = [positive_int(row[4]) for row in rows]
    except (InvalidOperation, ValueError):
        raise MigrationError('Warning: BConnect returned an invalid fcs_type; expected 1 or 2.') from None
    counts = Counter(kinds)
    if counts.keys() - ACCOUNT_CODES.keys():
        raise MigrationError('Warning: BConnect returned an unexpected fcs_type; expected 1 or 2.')
    if len(rows) != 2 or any(counts[kind] != 1 for kind in ACCOUNT_CODES):
        raise MigrationError(
            'Warning: expected one active BConnect row of each type. '
            f'Found {counts[1]} cash (type 1) and {counts[2]} treasury (type 2).'
        )
    balances = {}
    for kind, (legacy_id, label, name, raw, _) in zip(kinds, rows):
        code = ACCOUNT_CODES[kind]
        try:
            legacy_id = positive_int(legacy_id)
        except (InvalidOperation, ValueError):
            raise MigrationError(f'BConnect {code}: invalid source ID.') from None
        try:
            value = Decimal(str(raw))
        except InvalidOperation:
            raise MigrationError(f'BConnect {code}: invalid balance.') from None
        if not value.is_finite() or value.copy_abs() >= 10**13:
            raise MigrationError(f'BConnect {code}: balance is outside the cashier journal range.')
        rounded = value.quantize(Decimal('.01'), rounding=ROUND_HALF_UP)
        if rounded.copy_abs() >= 10**13:
            raise MigrationError(f'BConnect {code}: rounded balance is outside the cashier journal range.')
        balances[code] = dict(id=legacy_id, code=str(label or ''), name=str(name or ''),
                              amount=format(rounded or Decimal(0), '.2f'))
        if rounded != value:
            balances[code]['source_amount'] = format(value, 'f')
    return balances


def read_balances(server, config):
    trust = config.get('TRUST_BCONNECT_CERTIFICATE', False)
    try:
        with source_cursor(server, config, trust, ('F_Cash_Store',)) as cur:
            cur.execute(QUERY)
            rows = list(cur)
    except MigrationError as exc:
        raise OpeningConnectionError(str(exc)) from None
    return checked_balances(rows)


def branch_opening(env, request):
    """Run in the Branch Odoo shell; keep all dependencies local to this function."""
    from decimal import Decimal

    from odoo import fields

    action = request['action']
    if action not in ('stores', 'check', 'apply'):
        raise ValueError('Unknown cashier opening action.')
    if env.cr.dbname != request['database']:
        raise ValueError('The Branch database does not match servers.csv.')
    if 'ab_sales_cashier_api' not in env or not hasattr(env['ab_sales_cashier_api'], 'cashier_post_opening'):
        raise ValueError('The Branch cashier opening workflow is not installed.')
    inventory = env['ab_sales_inventory']
    replica = inventory._offline_replica()
    db_uuid = env['ir.config_parameter'].sudo().get_param('database.uuid')
    if not inventory._offline_enabled() or len(replica) != 1 or not replica.active or not db_uuid:
        raise ValueError('Missing active Branch database identity.')
    identity = dict(serial=replica.db_serial, uuid=db_uuid)
    stores = replica.allowed_sales_store_ids.filtered(lambda store: store.active and store.allow_sale)
    if action == 'stores':
        return dict(identity=identity, stores=[dict(id=s.id, code=s.code, name=s.name)
                                              for s in stores.sorted('id')])
    store = stores.filtered(lambda s: s.id == request['store']['id'] and s.code == request['store']['code'])
    if identity != request['identity'] or len(store) != 1:
        raise ValueError('The Branch or selected store no longer matches the selection.')
    api = env['ab_sales_cashier_api']
    account_model = env['ab_sales_cashier_account'].sudo().with_context(active_test=True)
    balances = request['balances']
    accounts = account_model.search(
        account_model._store_domain(store) & fields.Domain('code', 'in', list(balances))
    )
    if len(accounts) != 2 or {a.code for a in accounts} != {'cash', 'treasury'} or any(
        a.account_type != a.code for a in accounts
    ):
        raise ValueError('The selected store needs active accounts with codes and types cash and treasury.')
    mapping = {a.code: dict(id=a.id, reference=a.reference, name=a.name) for a in accounts}
    counts = {str(a.id): balances[a.code]['amount'] for a in accounts}
    if action == 'apply' and mapping != request['accounts']:
        raise ValueError('The Branch account mapping changed after preview.')

    journal = env['ab_sales_cashier_header'].sudo()
    if action == 'apply':
        from odoo.addons.ab_sales_cashier.models.journal import amount

        store = api._opening_store(store.id)
        drawer = journal._journal_drawer(store)
    notes = request['notes']
    existing = journal.search(fields.Domain('notes', '=', notes), limit=2)
    if existing:
        if (len(existing) != 1 or existing.store_id != store or existing.state != 'posted'
                or existing.entry_type != 'opening' or len(existing.line_ids) != len(counts)
                or any(line.line_type != 'opening' for line in existing.line_ids)
                or {str(line.account_id.id): Decimal(str(line.amount)) for line in existing.line_ids}
                != {account: Decimal(value) for account, value in counts.items()}):
            raise ValueError('This BConnect source already has a conflicting cashier opening.')
        return dict(state='existing', reference=existing.reference, id=existing.id, accounts=mapping)
    if action == 'check':
        drawer = journal._drawer_snapshot(store)
    current = {str(account.id): format(value, '.2f') for account, value in api._balances(store).items()}
    drawer_state = dict(cutoff=drawer.cutoff, shift=drawer.shift,
                        balances={account: current.get(account, '0.00') for account in counts})
    if action == 'check':
        return dict(state='ready', accounts=mapping, drawer=drawer_state)
    if drawer_state != request['drawer']:
        raise ValueError('The Branch cashier journal changed after preview. Review the balances again.')
    # Append to the journal under its normal lock and preserve ownership of the open shift.
    entry = journal._drawer_entry(drawer, 'opening', employee=drawer.employee.id, notes=notes, line_ids=[
        fields.Command.create(dict(account_id=int(account), amount=amount(value), line_type='opening'))
        for account, value in counts.items()
    ])
    entry._post_drawer_entry(drawer, env.uid)
    return dict(state='posted', reference=entry.reference, id=entry.id)


def branch_shell(server, action, **params):
    alias, db = server['ssh_alias'], server['branch_odoo_db']
    uncertain = action == 'apply'
    request = json.dumps(dict(params, action=action, database=db))
    script = (
        'import json\n'
        'from odoo.exceptions import UserError\n'
        f'{getsource(branch_opening)}\n'
        f'request = json.loads({request!r})\n'
        'try:\n'
        '    with env.registry.cursor() as cr:\n'
        '        if request["action"] != "apply":\n'
        '            cr.execute("SET TRANSACTION READ ONLY")\n'
        '        result = branch_opening(env(cr=cr, context={"lang": "en_US"}), request)\n'
        'except (UserError, ValueError) as exc:\n'
        '    result = {"error": str(exc)}\n'
        'print(json.dumps(result))\n'
    )
    try:
        command = [*SSH, alias, shlex.join(odoo_shell(db, BRANCH_CONFIG))]
        run = subprocess.run(command, input=script, text=True, capture_output=True, timeout=180, check=False)
    except subprocess.TimeoutExpired:
        raise OpeningConnectionError(f'{alias}: Branch Odoo shell timed out.', uncertain=uncertain) from None
    except OSError:
        raise OpeningConnectionError(f'{alias}: could not start the Branch SSH command.') from None
    if run.returncode == 255:
        raise OpeningConnectionError(f'{alias}: Branch SSH failed; SSH safeguards are unchanged.', uncertain=uncertain)
    try:
        result = json.loads(run.stdout)
    except ValueError:
        raise OpeningConnectionError(
            f'{alias}: no result from the Branch Odoo shell (exit {run.returncode}).', uncertain=uncertain,
        ) from None
    if run.returncode or 'error' in result:
        raise MigrationError(f'{alias}: {result.get("error", "cashier opening failed")}')
    return result


def choose_store(stores):
    for index, store in enumerate(stores, 1):
        print(f'{index}. {store["code"]}: {store["name"]}', flush=True)
    choice = input(f'Choose the destination store [1–{len(stores)}, Enter to skip Branch]: ').strip()
    if not choice.isascii() or not choice.isdecimal() or len(choice) > len(str(len(stores))):
        raise MigrationError('No valid store selected.')
    index = int(choice)
    if not 1 <= index <= len(stores):
        raise MigrationError('No valid store selected.')
    return stores[index - 1]


def migrate_branch_opening(server, config, *, dry_run):
    balances = read_balances(server, config)
    scope = branch_shell(server, 'stores')
    stores = scope['stores']
    if not stores:
        raise MigrationError('No active, allowed sales stores.')
    store = stores[0] if len(stores) == 1 else choose_store(stores)
    print(f'Destination store: {store["code"]}: {store["name"]}', flush=True)

    # A source without store identifiers is one balance pool, not one per destination.
    source = [server['bconnect_branch_ip'], config['MSSQL_DATABASE'].casefold()]
    key = sha256(json.dumps(source).encode()).hexdigest()[:24]
    params = dict(identity=scope['identity'], store=store, balances=balances, notes=f'BConnect cashier opening {key}')
    preview = branch_shell(server, 'check', **params)
    for code in ACCOUNT_CODES.values():
        row = balances[code]
        account = preview['accounts'][code]
        if preview['state'] == 'ready':
            current = preview['drawer']['balances'][str(account['id'])]
            total = Decimal(current) + Decimal(row['amount'])
            detail = f'current {current}; add {row["amount"]}; resulting {total:.2f}'
        else:
            detail = row['amount']
        if 'source_amount' in row:
            detail = f'BConnect {row["source_amount"]} rounded to {row["amount"]}; {detail}'
        print(f'{store["code"]}: BConnect #{row["id"]} {row["code"]!r} {row["name"]!r} '
              f'-> {code} ({account["name"]}): {detail}', flush=True)

    path = DATA_ROOT / f'cashier-opening-{key}.json'
    snapshot = json.dumps(dict(params, accounts=preview['accounts'], source=source), sort_keys=True).encode() + b'\n'
    reserved = os.path.lexists(path)
    if reserved and (path.is_symlink() or not path.is_file() or path.read_bytes() != snapshot):
        raise MigrationError(f'The source already has a different snapshot or destination: {path}. Inspect before retrying.')
    if preview['state'] == 'existing':
        print(f'Existing opening #{preview["id"]} ({preview["reference"]}); nothing posted.', flush=True)
        return 'existing'
    if dry_run:
        return 'previewed'
    if read_balances(server, config) != balances:
        raise MigrationError('BConnect balances changed after preview.')
    if not reserved:
        create_once(path, snapshot)
    result = branch_shell(server, 'apply', accounts=preview['accounts'], drawer=preview['drawer'], **params)
    print(f'{store["code"]}: {result["state"]} opening #{result["id"]} ({result["reference"]}).', flush=True)
    return result['state']


def connection_choice():
    while True:
        answer = input('Connection failed: [R]etry Branch, [S]kip Branch (default), or [Q]uit: ').strip().lower()
        if answer in ('r', 'retry', 's', 'skip', '', 'q', 'quit'):
            return answer[:1] or 's'


def migrate_cashier_opening(servers, config, *, dry_run):
    if not sys.stdin.isatty():
        raise MigrationError('Cashier opening requires an interactive terminal.')
    if config.get('TRUST_BCONNECT_CERTIFICATE'):
        print('Warning: BConnect SQL Server certificates are not being verified.', flush=True)
    outcomes = Counter()
    quit_run = False
    for server in servers:
        alias = server['ssh_alias']
        print(f'Branch: {alias}', flush=True)
        uncertain = False
        while True:
            try:
                state = migrate_branch_opening(server, config, dry_run=dry_run)
            except OpeningConnectionError as exc:
                print(exc, flush=True)
                uncertain |= exc.uncertain
                if uncertain:
                    print('Posting may have committed. Verify the same opening, or retry with the same store.', flush=True)
                try:
                    choice = connection_choice()
                except EOFError:
                    choice = 'q'
                if choice == 'r':
                    continue
                quit_run = choice == 'q'
                state = 'skipped'
            except MigrationError as exc:
                print(exc, flush=True)
                state = 'skipped'
            except EOFError:
                quit_run = True
                state = 'skipped'
            if uncertain and state not in ('posted', 'existing'):
                state = 'needs verification'
            if state in ('skipped', 'needs verification'):
                print(f'{alias}: {state}.', flush=True)
            outcomes[state] += 1
            break
        if quit_run:
            break
    outcomes['not processed'] = len(servers) - sum(outcomes.values())
    print('Cashier openings: ' + ', '.join(
        f'{outcomes[state]} {state}'
        for state in ('posted', 'existing', 'previewed', 'skipped', 'needs verification', 'not processed')
    ) + '.', flush=True)
    return not any(outcomes[state] for state in ('skipped', 'needs verification', 'not processed'))
