import argparse
import ast
import base64
import csv
import hashlib
import io
import json
import shutil
import subprocess
import tarfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parent
TRANSPORT_VERSION = '1.1.6'
ADAPTER_VERSION = '1.0.6'
ADDONS = ('ab_crm_messaging', 'ab_crm_sales_workspace', 'ab_crm_website',
          'ab_crm_telegram', 'ab_crm_whatsapp_workspace', 'ab_sales')
MODULES = ('__init__', 'durable_auth_worker', 'auth_config', 'auth_receiver', 'auth_worker', 'backup',
           'channel_registry', 'channel_supervisor', 'queue_owner', 'channel_runtime', 'channel_partition', 'channel_monitor', 'config',
           'health', 'main', 'media', 'observability', 'odoo', 'ops', 'providers',
           'queue_transfer', 'receiver', 'reconcile', 'sqlite_storage', 'storage',
           'telegram_pairing', 'telegram_setup', 'timing', 'worker', 'website', 'website_media_protocol')


def wheel(destination, name, version, files, dependencies):
    metadata = f'{name}-{version}.dist-info'
    files = dict(files)
    source_files = dict(files)
    files[metadata + '/LICENSE'] = (ROOT.parent / 'LICENSE').read_bytes()
    files[metadata + '/METADATA'] = ('Metadata-Version: 2.1\nName: ' + name.replace('_', '-')
        + '\nVersion: ' + version + '\nRequires-Python: >=3.12\n'
        + ''.join('Requires-Dist: ' + item + '\n' for item in dependencies) + '\n').encode()
    files[metadata + '/WHEEL'] = b'Wheel-Version: 1.0\nGenerator: channel-services\nRoot-Is-Purelib: true\nTag: py3-none-any\n'
    records = io.StringIO()
    writer = csv.writer(records, lineterminator='\n')
    for path, data in sorted(files.items()):
        digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b'=').decode()
        writer.writerow((path, 'sha256=' + digest, len(data)))
    writer.writerow((metadata + '/RECORD', '', ''))
    files[metadata + '/RECORD'] = records.getvalue().encode()
    result = destination / f'{name}-{version}-py3-none-any.whl'
    with ZipFile(result, 'x', compression=ZIP_DEFLATED) as archive:
        for path, data in sorted(files.items()):
            item = ZipInfo(path, date_time=(2026, 11, 29, 0, 0, 0))
            item.compress_type = ZIP_DEFLATED
            item.external_attr = 0o644 << 16
            archive.writestr(item, data)
    source_files['LICENSE'] = (ROOT.parent / 'LICENSE').read_bytes()
    source_files['pyproject.toml'] = (
        '[build-system]\nrequires = ["setuptools>=68"]\nbuild-backend = "setuptools.build_meta"\n\n'
        '[project]\nname = ' + json.dumps(name.replace('_', '-')) + '\nversion = '
        + json.dumps(version) + '\nrequires-python = ">=3.12"\ndependencies = '
        + json.dumps(dependencies) + '\n\n[tool.setuptools.packages.find]\ninclude = '
        + json.dumps([name + '*']) + '\n\n[tool.setuptools.package-data]\n'
        + json.dumps(name) + ' = ["migrations/*.sql"]\n').encode()
    source = destination / f'{name}-{version}.tar.gz'
    with tarfile.open(source, 'x:gz') as archive:
        for path, data in sorted(source_files.items()):
            item = tarfile.TarInfo(f'{name}-{version}/' + path)
            item.size = len(data)
            item.mode = 0o644
            archive.addfile(item, io.BytesIO(data))
    return {'file': result.name, 'sha256': hashlib.sha256(result.read_bytes()).hexdigest(),
            'source': source.name, 'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest()}


def build(destination):
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    gateway = ROOT.parent / 'crm_messaging_gateway'
    dependencies = [line for line in (gateway / 'requirements.lock').read_text().splitlines()
                    if line and not line.startswith('psycopg')]
    files = {'channel_transport/' + module + '.py': (gateway / 'app' / (module + '.py')).read_bytes()
             for module in MODULES}
    files['channel_transport/__init__.py'] = f"__version__ = '{TRANSPORT_VERSION}'\n".encode()
    files['channel_transport/migrations/sqlite.sql'] = (gateway / 'migrations/sqlite.sql').read_bytes()
    releases = [wheel(destination, 'channel_transport', TRANSPORT_VERSION, files, dependencies)]
    for name in ('fastwhatsapp', 'fastelegram', 'fastecommerce'):
        files = {name + '/' + path.name: path.read_bytes() for path in (ROOT / name).glob('*.py')}
        releases.append(wheel(destination, name, ADAPTER_VERSION, files, ['channel-transport==' + TRANSPORT_VERSION]))
    (destination / 'requirements.lock').write_text('\n'.join(dependencies) + '\n')
    (destination / 'releases.json').write_text(json.dumps(releases, indent=2) + '\n')
    addons = []
    source_hashes = {}
    for name in ADDONS:
        addon = ROOT.parent / name
        manifest = ast.literal_eval((addon / '__manifest__.py').read_text())
        if not manifest.get('developer') or not manifest.get('author'):
            raise ValueError('Missing addon developer or author: ' + name)
        filename = name + '-' + manifest['version'] + '.zip'
        with ZipFile(destination / filename, 'x', compression=ZIP_DEFLATED) as archive:
            for path in sorted(addon.rglob('*')):
                relative = path.relative_to(ROOT.parent)
                if not path.is_file() or path.is_symlink():
                    continue
                if any(part in ('tests', '__pycache__', '.git', '.pytest_cache', 'migrations')
                       or part.startswith('.') for part in relative.parts):
                    continue
                if path.suffix in ('.pyc', '.pyo', '.log', '.db', '.sqlite', '.sqlite3', '.pem', '.key'):
                    continue
                data = path.read_bytes()
                source_hashes[str(relative)] = hashlib.sha256(data).hexdigest()
                if path.name == '__manifest__.py':
                    packaged = ast.literal_eval(data.decode())
                    packaged.get('assets', {}).pop('web.assets_unit_tests', None)
                    data = (repr(packaged) + '\n').encode()
                item = ZipInfo(str(relative), date_time=(2026, 11, 29, 0, 0, 0))
                item.compress_type = ZIP_DEFLATED
                item.external_attr = 0o644 << 16
                archive.writestr(item, data)
        addons.append({'name': name, 'version': manifest['version'], 'file': filename,
                       'sha256': hashlib.sha256((destination / filename).read_bytes()).hexdigest()})
    (destination / 'addons.json').write_text(json.dumps(addons, indent=2) + '\n')
    (destination / 'deploy').mkdir()
    deployment_files = [path for path in (ROOT / 'deploy').iterdir()
                        if path.name.startswith('crm-channel') or path.suffix not in ('.service', '.timer')]
    for path in deployment_files:
        shutil.copyfile(path, destination / 'deploy' / path.name)
    for filename in ('README.md', 'CUTOVER.md', 'VALIDATION.md', 'RELEASE.md', 'install.py'):
        shutil.copyfile(ROOT / filename, destination / filename)
    commit = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, check=True, capture_output=True).stdout.decode().strip()
    diff = subprocess.run(['git', 'diff', '--binary', 'HEAD'], cwd=ROOT, check=True, capture_output=True).stdout
    for path in [*(gateway / 'app' / (module + '.py') for module in MODULES),
                 gateway / 'migrations/sqlite.sql', gateway / 'requirements.lock',
                 *ROOT.glob('*.py'), *ROOT.glob('*.md'), *deployment_files,
                 *(path for name in ('fastwhatsapp', 'fastelegram', 'fastecommerce')
                   for path in (ROOT / name).glob('*.py'))]:
        if path.is_file():
            source_hashes[str(path.relative_to(ROOT.parent))] = hashlib.sha256(path.read_bytes()).hexdigest()
    provenance = {'source_sha256': source_hashes, 'commit': commit, 'tracked_diff_sha256': hashlib.sha256(diff).hexdigest(),
                  'note': 'Package checksums cover untracked source inputs; the diff hash covers tracked changes only.'}
    (destination / 'provenance.json').write_text(json.dumps(provenance, indent=2) + '\n')
    checksums = {str(path.relative_to(destination)): hashlib.sha256(path.read_bytes()).hexdigest()
                 for path in sorted(destination.rglob('*')) if path.is_file()}
    (destination / 'artifacts.json').write_text(json.dumps(checksums, indent=2) + '\n')
    return releases


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', required=True)
    print(json.dumps(build(parser.parse_args().output)))
