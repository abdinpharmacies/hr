#!/usr/bin/env bash
set -eu

if (( $# < 1 )); then
    printf 'Usage: bash migrate_inventory.sh servers.csv [--migrate-stock|--migrate-transfer|--migrate-odoo-sales [--from DATE --to DATE --dry-run]]\n' >&2
    exit 2
fi

servers=$1
shift
if (( $# == 0 )); then
    printf '%s\n' '1. Migrate Stock (item_class_store)' '2. Migrate Pending Transfers (Store_Trans_h)' '3. Import Bills (Odoo)'
    read -r -p 'Choose 1, 2, or 3: ' choice || exit 2
    case "$choice" in
        1) set -- --migrate-stock ;;
        2) set -- --migrate-transfer ;;
        3) set -- --migrate-odoo-sales ;;
        *) printf 'Choose 1, 2, or 3.\n' >&2; exit 2 ;;
    esac
fi

case "$1" in
    --migrate-stock|--migrate-transfer|--migrate-odoo-sales) ;;
    *) printf 'Expected --migrate-stock, --migrate-transfer, or --migrate-odoo-sales.\n' >&2; exit 2 ;;
esac

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
exec /opt/odoo19/venv19/bin/python -B "$script_dir/migrate_inventory_cli.py" "$servers" "$@"
