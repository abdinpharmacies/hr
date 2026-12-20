"""Central launcher for inventory, historical bills and cashier openings."""
import argparse
import fcntl
from hashlib import sha256
import json
import os
import socket
import sys
from pathlib import Path

import migrate_inventory_central as stock
from migrate_cashier_opening import migrate_cashier_opening
from migrate_inventory_transfers import migrate_transfers
from migrate_odoo_sales import date_range, migrate_sales


def run_id(servers):
    identity = sorted((row['ssh_alias'], row['branch_odoo_db'], row['bconnect_branch_ip']) for row in servers)
    return 'stock-' + sha256(json.dumps(identity).encode()).hexdigest()[:20]


def run_stock(path, servers, config):
    if not sys.stdin.isatty():
        raise stock.MigrationError('Stock migration needs an operator to confirm that stock writers are paused.')
    identity = run_id(servers)
    print('Opening stock uses all enabled destinations in servers.csv.')
    print(f'Resume ID: {identity}', flush=True)
    if input('Type PAUSED to confirm stock writers are paused on Central and all enabled Branches: ') != 'PAUSED':
        raise stock.MigrationError('Stock migration cancelled; no stock was written.')
    args = ['--servers', str(path), '--run-id', identity, '--stores-closed', '--apply']
    for row in servers:
        args.extend(('--branch', row['ssh_alias']))
    if config.get('TRUST_BCONNECT_CERTIFICATE'):
        args.append('--trust-bconnect-certificate')
    stock.main(args)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('servers', type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--migrate-stock', action='store_true')
    mode.add_argument('--migrate-transfer', action='store_true')
    mode.add_argument('--migrate-odoo-sales', action='store_true')
    mode.add_argument('--migrate-cashier-opening', action='store_true')
    parser.add_argument('--from', dest='date_from')
    parser.add_argument('--to', dest='date_to')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    if not args.migrate_odoo_sales and (args.date_from is not None or args.date_to is not None):
        parser.error('--from and --to apply only to --migrate-odoo-sales.')
    if args.dry_run and not (args.migrate_odoo_sales or args.migrate_cashier_opening):
        parser.error('--dry-run applies only to --migrate-odoo-sales and --migrate-cashier-opening.')
    if socket.gethostname().split('.')[0] != 'demo-erp':
        parser.error('Run this launcher only on the confirmed Central host (demo-erp).')
    servers = stock.load_servers(args.servers)
    if not servers:
        raise stock.MigrationError('No enabled destinations in servers.csv.')
    if not args.migrate_cashier_opening:
        stock.check_central_config()
    os.umask(0o077)
    root = stock.DATA_ROOT
    if not root.is_dir() or root.is_symlink() or root.stat().st_uid != os.geteuid() or root.stat().st_mode & 0o077:
        raise stock.MigrationError('The migration directory must be private and owned by the operator.')
    lock_path = root / '.launcher.lock'
    lock_fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(lock_fd, 'r+') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise stock.MigrationError('An inventory migration is already running.') from None
        if args.migrate_stock:
            run_stock(args.servers, servers, stock.settings())
        elif args.migrate_transfer:
            migrate_transfers(servers, stock.settings())
        elif args.migrate_cashier_opening:
            if not migrate_cashier_opening(servers, stock.settings(), dry_run=args.dry_run):
                raise SystemExit(1)
        else:
            start, end = date_range(args.date_from, args.date_to)
            print(f'Odoo paid bills: {start} to {end} inclusive.', flush=True)
            migrate_sales(servers, start, end, apply=not args.dry_run)


if __name__ == '__main__':
    try:
        main()
    except (stock.MigrationError, EOFError, OSError, ValueError, TypeError, KeyError, ArithmeticError,
            SyntaxError, ImportError) as exc:
        message = str(exc) if isinstance(exc, stock.MigrationError) else type(exc).__name__
        raise SystemExit(f'Inventory migration stopped: {message}') from None
