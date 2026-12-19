#!/usr/bin/env bash
set -eu

if (( $# < 1 )); then
    printf 'Usage: bash migrate_inventory.sh servers.csv [--migrate-stock | --migrate-transfer | --migrate-odoo-sales [--from DATE --to DATE --dry-run] | --migrate-cashier-opening [--dry-run]]\n' >&2
    exit 2
fi

servers=$1
shift
if (( $# == 0 )); then
    printf '%s\n' '1. Migrate Stock (item_class_store)' '2. Migrate Pending Transfers (Store_Trans_h)' '3. Import Bills (Odoo)' '4. Import Cash & Treasury Opening Balances (BConnect; posts automatically)'
    read -r -p 'Choose 1, 2, 3, or 4: ' choice || exit 2
    case "$choice" in
        1) set -- --migrate-stock ;;
        2) set -- --migrate-transfer ;;
        3) set -- --migrate-odoo-sales ;;
        4) set -- --migrate-cashier-opening ;;
        *) printf 'Choose 1, 2, 3, or 4.\n' >&2; exit 2 ;;
    esac
fi

case "$1" in
    --migrate-stock|--migrate-transfer|--migrate-odoo-sales|--migrate-cashier-opening) ;;
    *) printf 'Expected --migrate-stock, --migrate-transfer, --migrate-odoo-sales, or --migrate-cashier-opening.\n' >&2; exit 2 ;;
esac

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
exec /opt/odoo19/venv19/bin/python -B "$script_dir/migrate_inventory_cli.py" "$servers" "$@"
