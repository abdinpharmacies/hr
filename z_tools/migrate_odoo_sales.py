"""Pull paid non-native bills from Branch and import immutable references on Central."""
from collections import Counter
from datetime import date, datetime, timedelta
import json
import shlex
import subprocess
import sys
from tempfile import TemporaryFile
from zoneinfo import ZoneInfo

from migrate_inventory_central import HERE, PYTHON, SSH, MigrationError

CONFIG = '/opt/odoo19/conf-erp19.conf'
SHELL = '/opt/odoo19/server/odoo-bin'
CENTRAL_DB = 'erp19'


def date_range(start, end):
    today = datetime.now(ZoneInfo('Africa/Cairo')).date()
    defaults = (today - timedelta(days=30), today)
    supplied = (start, end)
    dates = []
    for index, (label, default, value) in enumerate(zip(('From', 'To'), defaults, supplied)):
        if value is None and all(field is None for field in supplied):
            if not sys.stdin.isatty():
                raise MigrationError('Use --from and --to for a noninteractive date range.')
            value = input(f'{label} [{default.isoformat()}]: ').strip() or default.isoformat()
        if value is None:
            value = defaults[index].isoformat()
        try:
            parsed = date.fromisoformat(value)
        except ValueError:
            raise MigrationError('Use YYYY-MM-DD for both bill dates.') from None
        if parsed.isoformat() != value:
            raise MigrationError('Use YYYY-MM-DD for both bill dates.')
        dates.append(parsed)
    if not dates[0] <= dates[1] <= today:
        raise MigrationError('From must not be after To, and To must not be in the future.')
    return tuple(value.isoformat() for value in dates)


def shell(database):
    return ['sudo', '-n', '-u', 'odoo19', '--', PYTHON, '-B', SHELL, 'shell',
            '-c', CONFIG, '-d', database, '--no-http', '--workers=0', '--max-cron-threads=0',
            '--http-port=5069', '--gevent-port=5072', '--logfile=/dev/null']


def import_batch(identity, bills, apply):
    request = json.dumps(dict(serial=identity['serial'], origin=identity['origin'], bills=bills, apply=apply))
    script = (
        'import json\n'
        f'args = json.loads({request!r})\n'
        'try:\n'
        '    with env.registry.cursor(readonly=not args["apply"]) as cr:\n'
        '        model = env(cr=cr)["ab_sales_sync_request"]\n'
        '        if not hasattr(model, "_import_historical_bills"):\n'
        '            raise ValueError("Install ab_sales_historical_return on Central before using Import Bills")\n'
        '        result = model._import_historical_bills(**args)\n'
        'except (ValueError, KeyError) as exc:\n'
        '    result = {"error": str(exc)}\n'
        'print(json.dumps(result))\n'
    )
    try:
        result = subprocess.run(shell(CENTRAL_DB), input=script, text=True, capture_output=True, timeout=180,
                                check=False)
    except subprocess.TimeoutExpired:
        raise MigrationError('Central stopped responding. Rerun the same import to check committed bill IDs.') from None
    try:
        response = json.loads(result.stdout)
    except ValueError:
        raise MigrationError(f'Central Odoo did not return an import result (exit {result.returncode}).') from None
    if result.returncode or 'error' in response:
        raise MigrationError(f'Central: {response.get("error", "import failed")}')
    return response


def migrate_sales(servers, start, end, *, apply):
    export_source = (HERE / 'migrate_odoo_sales_extract.py').read_text(encoding='utf-8')
    seen = set()
    for index, server in enumerate(servers):
        alias, db = server['ssh_alias'], server['branch_odoo_db']
        command = [*SSH, alias, shlex.join(shell(db))]
        script = f'{export_source}\nexport(env, {start!r}, {end!r}, {db!r})\n'
        totals = Counter()
        with TemporaryFile(mode='w+t', encoding='utf-8') as stream:
            try:
                run = subprocess.run(command, input=script, text=True, stdout=stream, stderr=subprocess.PIPE,
                                     timeout=600, check=False)
            except subprocess.TimeoutExpired:
                raise MigrationError(
                    f'{alias}: timed out reading Odoo; no bills for this server were imported.') from None
            if run.returncode:
                raise MigrationError(f'{alias}: read-only Odoo export failed (exit {run.returncode}).') from None
            stream.seek(0)
            identity = json.loads(stream.readline())
            if identity['database'] != db or identity['serial'] in seen:
                raise MigrationError(f'{alias}: wrong database or duplicate Branch identity.')
            seen.add(identity['serial'])
            batch = []

            def flush():
                result = import_batch(identity, batch, apply)
                for key in ('imported', 'skipped', 'ready', 'review_ready', 'review_imported'):
                    totals[key] += result[key]
                for bill_id, issues in result['reviews']:
                    for issue in issues:
                        line = f' line {issue["line_id"]}' if 'line_id' in issue else ''
                        print(f'{alias}: bill {bill_id}{line}: needs review: {issue["message"]}', flush=True)
                for bill_id, message in result['errors']:
                    totals['failed'] += 1
                    print(f'{alias}: bill {bill_id}: {message}', flush=True)
                batch.clear()

            for line in stream:
                record = json.loads(line)
                if 'error' in record:
                    totals['failed'] += 1
                    print(f'{alias}: bill {record["id"]}: {record["error"]}', flush=True)
                else:
                    batch.append(record['bill'])
                    if len(batch) == 500:
                        flush()
            if batch or not any(
                    totals[key] for key in ('ready', 'skipped', 'imported', 'review_ready', 'review_imported')):
                flush()
        if apply:
            outcome = f'{totals["imported"]} imported as Paid, {totals["review_imported"]} imported for review'
        else:
            outcome = f'{totals["ready"]} ready as Paid, {totals["review_ready"]} ready for review (dry run)'
        print(f'{alias}: {outcome}, {totals["skipped"]} skipped, {totals["failed"]} failed.', flush=True)
        if index + 1 < len(servers):
            try:
                answer = input('Continue to the next server? [y/N] ').strip().lower()
            except EOFError:
                answer = ''
            if answer not in ('y', 'yes'):
                break
