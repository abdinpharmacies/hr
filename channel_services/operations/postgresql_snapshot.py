from datetime import datetime
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile
from zoneinfo import ZoneInfo


FILESTORE = Path('/opt/odoo19/.local/share/Odoo/filestore/crm19')
COMMAND = ['runuser', '-u', 'postgres', '--', 'pgbackrest', '--stanza=crm19']


def inventory():
    result = subprocess.check_output(COMMAND+['--output=json', 'info'], text=True, timeout=30)
    return json.loads(result)[0].get('backup', [])


def snapshot(destination):
    previous = inventory()
    kind = 'full' if not previous or datetime.now(ZoneInfo('Africa/Cairo')).weekday() == 6 else 'diff'
    connection = subprocess.Popen(
        ['runuser', '-u', 'postgres', '--', 'psql', '-X', '-qAt', '-d', 'crm19', '-v', 'ON_ERROR_STOP=1'],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    try:
        connection.stdin.write("BEGIN; SET LOCAL lock_timeout = '5s'; SET LOCAL idle_in_transaction_session_timeout = '20min'; LOCK TABLE ir_attachment IN SHARE MODE;\n")
        connection.stdin.write("SELECT COALESCE(jsonb_agg(a), '[]'::jsonb) FROM (SELECT DISTINCT store_fname,checksum FROM ir_attachment WHERE store_fname IS NOT NULL AND store_fname != '') a;\n")
        connection.stdin.flush()
        line = connection.stdout.readline()
        if not line:
            raise RuntimeError('Could not lock attachment metadata for a consistent backup')
        attachments = json.loads(line)
        subprocess.run(COMMAND+['--type='+kind, 'backup'], check=True, timeout=900)
        current = inventory()
        backup = max(current, key=lambda item: item['timestamp']['stop'])
        if backup['label'] in {item['label'] for item in previous}:
            raise RuntimeError('No new PostgreSQL backup was recorded')
        checksums = {}
        with tarfile.open(destination/'filestore.tar.gz', 'w:gz') as archive:
            for attachment in attachments:
                name, checksum = attachment['store_fname'], attachment['checksum']
                if name in checksums:
                    if checksum and checksums[name] != checksum:
                        raise RuntimeError('Conflicting attachment checksums')
                    continue
                source = FILESTORE/name
                if source.is_symlink() or not source.resolve().is_relative_to(FILESTORE.resolve()):
                    raise RuntimeError('Unsafe attachment path')
                with source.open('rb') as stream:
                    actual = hashlib.file_digest(stream, 'sha1').hexdigest()
                    if checksum and actual != checksum:
                        raise RuntimeError('Attachment checksum mismatch')
                    stream.seek(0)
                    archive.addfile(archive.gettarinfo(str(source), arcname='crm19/'+name), stream)
                checksums[name] = actual
    finally:
        if connection.poll() is None:
            try:
                connection.communicate('ROLLBACK;\n\\q\n', timeout=10)
            except subprocess.TimeoutExpired:
                connection.kill()
                connection.communicate()
        connection.stdout.close()
        connection.stderr.close()
    with tarfile.open(destination/'filestore.tar.gz', 'r:gz') as archive:
        for member in archive:
            with archive.extractfile(member) as stream:
                if hashlib.file_digest(stream, 'sha1').hexdigest() != checksums[member.name.removeprefix('crm19/')]:
                    raise RuntimeError('Archived attachment checksum mismatch')
    record = {'database': 'crm19', 'attachments': len(checksums), 'snapshot_consistent': True,
              'postgresql': {'stanza': 'crm19', 'repository': '/var/backups/crm19-postgresql',
                             'label': backup['label'], 'type': backup['type'],
                             'timestamp': backup['timestamp'], 'restore_target': 'immediate'}}
    (destination/'snapshot.json').write_text(json.dumps(record, indent=2))


if __name__ == '__main__':
    snapshot(Path(sys.argv[1]))
