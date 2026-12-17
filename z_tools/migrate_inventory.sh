#!/usr/bin/env bash
set -eu

if (( $# < 1 || $# > 2 )); then
    printf 'Usage: bash migrate_inventory.sh servers.csv [--migrate-stock|--migrate-transfer]\n' >&2
    exit 2
fi

servers=$1
mode=${2-}
if (( $# == 1 )); then
    printf '%s\n' '1. Migrate Stock (item_class_store)' '2. Migrate Pending Transfers (Store_Trans_h)'
    read -r -p 'Choose 1 or 2: ' choice || exit 2
    case "$choice" in
        1) mode=--migrate-stock ;;
        2) mode=--migrate-transfer ;;
        *) printf 'Choose 1 or 2.\n' >&2; exit 2 ;;
    esac
fi

case "$mode" in
    --migrate-stock|--migrate-transfer) ;;
    *) printf 'Expected --migrate-stock or --migrate-transfer.\n' >&2; exit 2 ;;
esac

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
exec /opt/odoo19/venv19/bin/python -B "$script_dir/migrate_inventory_cli.py" "$servers" "$mode"
