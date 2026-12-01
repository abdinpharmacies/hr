import argparse
import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from uuid import UUID

from .channel_registry import PROVIDERS
from .queue_transfer import canonical, digest_records, read_export, sync_directory


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate manifest key')
        result[key] = value
    return result


def load_manifest(path):
    value = json.loads(Path(path).read_text(), object_pairs_hook=unique_object)
    if set(value) != {'version', 'accounts', 'auth_sources'} or value['version'] != 1:
        raise ValueError('Unsupported partition manifest')
    owners, bots = {}, {}
    identities = set()
    for code, account in value['accounts'].items():
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}', code):
            raise ValueError('Invalid account code')
        if set(account) != {'channel', 'provider_account'} or account['channel'] not in PROVIDERS:
            raise ValueError('Invalid account assignment')
        identity = account['provider_account']
        channel = account['channel']
        if not isinstance(identity, str) or not identity:
            raise ValueError('Missing provider identity')
        if channel == 'fastecommerce':
            if str(UUID(identity)) != identity:
                raise ValueError('Invalid website source UUID')
        elif not identity.isascii() or not identity.isdecimal():
            raise ValueError('Invalid provider identity')
        if (channel, identity) in identities:
            raise ValueError('Multiply assigned provider identity')
        identities.add((channel, identity))
        owners[code] = channel
        if channel == 'fastelegram':
            bots[identity] = channel
    for source, account in value['auth_sources'].items():
        if str(UUID(source)) != source or owners.get(account) != 'fastwhatsapp':
            raise ValueError('Authentication records must belong to a WhatsApp account')
        owners['auth:' + source] = 'fastwhatsapp'
    if not owners:
        raise ValueError('An explicit account inventory is required')
    return owners, bots


def partition(source, manifest, destination, *, quiesced=False):
    if not quiesced:
        raise ValueError('Explicit quiescence confirmation is required')
    owners, bots = load_manifest(manifest)
    target = Path(destination)
    if target.exists() or target.parent.stat().st_mode & 0o077:
        raise ValueError('Use a new destination inside a private directory')
    audits = {}
    iterator = read_export(source)
    observed = []
    while True:
        try:
            item = next(iterator)
        except StopIteration as end:
            expected = end.value
            break
        observed.append(item)
        table, row = item['table'], item['row']
        if table == 'incoming_event':
            if row['id'] in audits:
                raise ValueError('Duplicate incoming event ID')
            audits[row['id']] = owners.get(row['account'])
    if digest_records(observed) != expected:
        raise ValueError('Source queue digest mismatch')
    selected = {channel: [] for channel in PROVIDERS}
    for item in observed:
        table, row = item['table'], item['row']
        if table == 'operator_audit':
            channel = audits.get(row['event_id'])
        elif table == 'telegram_polling':
            channel = bots.get(row['provider_account'])
        else:
            channel = owners.get(row['account'])
        if channel not in selected:
            raise ValueError('Unclassified record or orphan audit; partition aborted')
        selected[channel].append(item)
    staging = Path(tempfile.mkdtemp(prefix='.partition-', dir=target.parent))
    try:
        evidence = {'source': expected, 'channels': {}}
        for channel, records in selected.items():
            summary = digest_records(records)
            evidence['channels'][channel] = summary
            path = staging / (channel + '.jsonl')
            with path.open('x') as output:
                os.chmod(path, 0o600)
                output.write(canonical({'format': 'crm-queue-v1'}) + '\n')
                for item in records:
                    output.write(canonical(item) + '\n')
                output.write(canonical({'summary': summary}) + '\n')
                output.flush()
                os.fsync(output.fileno())
        path = staging / 'verification.json'
        path.write_text(canonical(evidence) + '\n')
        os.chmod(path, 0o600)
        with path.open('rb') as stream:
            os.fsync(stream.fileno())
        sync_directory(staging)
        staging.rename(target)
        sync_directory(target.parent)
        return evidence
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', required=True)
    parser.add_argument('--manifest', required=True)
    parser.add_argument('--destination', required=True)
    parser.add_argument('--quiesced', action='store_true')
    args = parser.parse_args()
    print(json.dumps(partition(args.source, args.manifest, args.destination, quiesced=args.quiesced)))


if __name__ == '__main__':
    main()
