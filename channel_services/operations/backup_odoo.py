import argparse
import configparser
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import sqlite3
import time
import subprocess
import tarfile


ROOT = Path('/var/backups/crm19-daily')
CONFIG = Path('/opt/odoo19/odoo19.conf')
FILESTORE = Path('/opt/odoo19/.local/share/Odoo/filestore/crm19')
PYTHON = '/opt/odoo19/venv19/bin/python'


def run(args, **kwargs):
    return subprocess.run(args, check=True, timeout=900, **kwargs)


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def snapshot(destination):
    import psycopg2

    config = configparser.ConfigParser()
    config.read(CONFIG)
    options = config['options']
    connection = {'dbname': 'crm19', 'user': options.get('db_user', 'odoo19')}
    for key, name in [('db_host', 'host'), ('db_port', 'port'), ('db_password', 'password')]:
        value = options.get(key)
        if value and value.lower() not in ('false', 'none'):
            connection[name] = value
    environment = os.environ.copy()
    for key, value in connection.items():
        environment[{'dbname': 'PGDATABASE', 'user': 'PGUSER', 'host': 'PGHOST',
                     'port': 'PGPORT', 'password': 'PGPASSWORD'}[key]] = value
    with psycopg2.connect(**connection) as database:
        database.set_session(isolation_level='REPEATABLE READ', readonly=True)
        with database.cursor() as cursor:
            cursor.execute('SELECT pg_export_snapshot()')
            identifier = cursor.fetchone()[0]
            cursor.execute("SELECT DISTINCT store_fname, checksum FROM ir_attachment WHERE store_fname IS NOT NULL AND store_fname != ''")
            attachments = cursor.fetchall()
            run(['pg_dump', '--format=custom', '--no-owner', '--snapshot='+identifier,
                 '--file='+str(destination/'database.dump'), 'crm19'], env=environment)
            checksums = {}
            with tarfile.open(destination/'filestore.tar.gz', 'w:gz') as archive:
                for name, checksum in attachments:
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
                        info = archive.gettarinfo(str(source), arcname='crm19/'+name)
                        archive.addfile(info, stream)
                    checksums[name] = actual
    with tarfile.open(destination/'filestore.tar.gz', 'r:gz') as archive:
        for member in archive:
            with archive.extractfile(member) as stream:
                if hashlib.file_digest(stream, 'sha1').hexdigest() != checksums[member.name.removeprefix('crm19/')]:
                    raise RuntimeError('Archived attachment checksum mismatch')
    run(['pg_restore', '--list', str(destination/'database.dump')], stdout=subprocess.DEVNULL)
    (destination/'snapshot.json').write_text(json.dumps({'database': 'crm19', 'attachments': len(checksums), 'snapshot_consistent': True}))


def retain():
    entries = sorted([p for p in ROOT.iterdir() if re.fullmatch(r'\d{8}T\d{6}Z', p.name)
                      and p.is_dir() and not p.is_symlink() and (p/'manifest.json').is_file()], reverse=True)
    daily, weekly, keep = set(), set(), set()
    for path in entries:
        date = datetime.strptime(path.name, '%Y%m%dT%H%M%SZ')
        day, week = date.date(), date.isocalendar()[:2]
        if day not in daily and len(daily) < 7:
            daily.add(day)
            keep.add(path)
        if week not in weekly and len(weekly) < 4:
            weekly.add(week)
            keep.add(path)
    for path in entries:
        if path not in keep:
            shutil.rmtree(path)


def backup():
    os.umask(0o077)
    identity = pwd.getpwnam('odoo19')
    ROOT.mkdir(mode=0o710, parents=True, exist_ok=True)
    if ROOT.is_symlink():
        raise RuntimeError('Unsafe backup directory')
    os.chown(ROOT, 0, identity.pw_gid)
    ROOT.chmod(0o710)
    with (ROOT/'.lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if shutil.disk_usage(ROOT).free < 5 * 1024**3:
            raise RuntimeError('Insufficient backup capacity')
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        destination = ROOT/('.partial-'+stamp)
        destination.mkdir(mode=0o700)
        os.chown(destination, identity.pw_uid, identity.pw_gid)
        run(['runuser', '-u', 'odoo19', '--', PYTHON, str(Path(__file__).resolve()),
             '--snapshot', str(destination)])
        channel_snapshots = {}
        for name in ['fastelegram', 'fastecommerce', 'fastwhatsapp']:
            run(['systemctl', 'start', 'crm-channel-backup@'+name+'.service'])
            directory = Path('/var/lib')/name/'backups'
            record = json.loads((directory/'.last-verified-backup.json').read_text())
            filename = record['file']
            if Path(filename).name != filename or not filename.startswith('queue-') or not filename.endswith('.db'):
                raise RuntimeError('Unsafe channel backup name')
            source = directory/filename
            if source.is_symlink() or not 0 <= time.time()-record['verified_at'] <= 300:
                raise RuntimeError('Channel backup is stale or unsafe')
            target = destination/(name+'-queue.db')
            shutil.copy2(source, target)
            if target.stat().st_size != record['size']:
                raise RuntimeError('Channel backup size mismatch')
            with sqlite3.connect('file:'+str(target)+'?mode=ro', uri=True) as database:
                if database.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
                    raise RuntimeError('Channel backup integrity failure')
            channel_snapshots[name] = record['verified_at']
        paths = [CONFIG, Path('/etc/nginx'), Path('/etc/cloudflared')]
        paths += [Path('/etc')/name for name in ['fastelegram', 'fastecommerce', 'fastwhatsapp']]
        paths += list(Path('/etc/systemd/system').glob('crm-*'))
        paths += list(Path('/etc/systemd/system').glob('crm19-*'))
        paths += [Path('/etc/systemd/system/cloudflared.service'), Path('/etc/systemd/system/odoo19.service')]
        with tarfile.open(destination/'configuration.tar.gz', 'w:gz') as archive:
            for path in paths:
                if path.exists():
                    archive.add(path, arcname=str(path).lstrip('/'))
        revisions = {}
        for name, path in [('addons', '/opt/odoo19/custom-addons'), ('core', '/opt/odoo19/server')]:
            revisions[name] = subprocess.check_output(['git', '-c', 'safe.directory='+path,
                '-C', path, 'rev-parse', 'HEAD'], text=True).strip()
        run(['git', '-c', 'safe.directory=/opt/odoo19/custom-addons', '-C',
             '/opt/odoo19/custom-addons', 'archive', '--format=tar.gz',
             '--output='+str(destination/'addons.tar.gz'), 'HEAD'])
        release = Path('/opt/crm-channels/current').resolve()
        with tarfile.open(destination/'channel-runtime.tar.gz', 'w:gz') as archive:
            for path in release.iterdir():
                if path.name == 'deploy' or path.suffix == '.whl' or path.name in ('install.py', 'requirements.lock', 'releases.json', 'artifacts.json', 'provenance.json'):
                    archive.add(path, arcname=path.name)
        revisions['channel_release'] = str(release)
        for name in ['artifacts.json', 'releases.json', 'provenance.json']:
            if (release/name).is_file():
                shutil.copy2(release/name, destination/('channel-'+name))
        manifest = {'created_at': stamp, 'revisions': revisions, 'channel_snapshot_times': channel_snapshots,
                    'files': {path.name: digest(path) for path in destination.iterdir() if path.is_file()},
                    'retention': {'daily': 7, 'weekly': 4}, 'off_host': False}
        (destination/'manifest.json').write_text(json.dumps(manifest, indent=2))
        for path in destination.iterdir():
            os.chown(path, 0, 0)
            path.chmod(0o600)
            with path.open('rb') as stream:
                os.fsync(stream.fileno())
        os.chown(destination, 0, 0)
        destination.chmod(0o700)
        destination.rename(ROOT/stamp)
        descriptor = os.open(ROOT, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        retain()
        print(json.dumps({'backup': str(ROOT/stamp), 'verified': True, 'off_host': False}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--snapshot', type=Path)
    args = parser.parse_args()
    if args.snapshot:
        snapshot(args.snapshot)
    else:
        backup()
