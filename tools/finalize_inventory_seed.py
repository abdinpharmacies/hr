"""Finalize a bulk seed from the seeder's independent physical counts in central Odoo shell."""
import json
import os
from pathlib import Path


def reject_duplicate_keys(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f'Duplicate manifest key: {key}')
        obj[key] = value
    return obj


def finalize(env, manifest_path, apply=False):
    manifest = json.loads(Path(manifest_path).read_text(), object_pairs_hook=reject_duplicate_keys)
    database_uuid = env['ir.config_parameter'].sudo().get_param('database.uuid')
    if (manifest['database'] != env.cr.dbname or manifest['database_uuid'] != database_uuid
            or env['ab_central_sync_operation']._param('role') != 'central'):
        raise ValueError('Seed manifest does not match this central database.')
    stores = manifest['stores']
    if not isinstance(stores, dict) or not stores:
        raise ValueError('List every completed store, including explicitly empty stores.')
    # Single transaction, including a failure on the last store.
    with env.cr.savepoint():
        for code, balances in sorted(stores.items()):
            store = env['ab_store'].search([('code', '=', code)])
            store.ensure_one()
            env['ab_inventory_rollout'].with_company(store.company_id)._finish_fresh_seed(store, balances)
            print(f'{code}: verified {len(balances)} batches')
    if apply:
        env.cr.commit()
    else:
        env.cr.rollback()
    print('Seed completion saved.' if apply else 'Dry run complete.')


if 'env' in globals():
    finalize(env, os.environ['INVENTORY_SEED_MANIFEST'], apply=os.environ.get('INVENTORY_SEED_APPLY') == '1')
