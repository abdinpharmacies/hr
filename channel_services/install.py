import argparse
import getpass
import hashlib
import json
import os
from pathlib import Path
import pwd
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request


CHANNELS = {'fastwhatsapp': 5088, 'fastelegram': 5089, 'fastecommerce': 5090}
ROOT = Path(__file__).resolve().parent


def checked_release(directory):
    directory = Path(directory).resolve()
    manifest = json.loads((directory / 'artifacts.json').read_text())
    if not isinstance(manifest, dict) or not manifest:
        raise ValueError('A verified release manifest is required')
    for name, digest in manifest.items():
        path = directory / name
        if Path(name).is_absolute() or '..' in Path(name).parts or path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(directory):
            raise ValueError('Invalid release member')
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError('Release checksum mismatch: ' + name)
    for name in ('requirements.lock', 'releases.json', 'deploy/crm-channel@.service'):
        if name not in manifest:
            raise ValueError('Release is missing required installation inputs')
    identity = hashlib.sha256((directory / 'artifacts.json').read_bytes()).hexdigest()
    return directory, manifest, identity


def private_json(path, value):
    path = Path(path)
    descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, 'w') as stream:
        json.dump(value, stream, indent=2)
        stream.write('\n')
        stream.flush()
        os.fsync(stream.fileno())


def validate_configuration(channel, value):
    try:
        from channel_transport.config import Settings
    except ImportError:
        sys.path.insert(0, str(ROOT.parent / 'crm_messaging_gateway'))
        from app.config import Settings
    previous = os.environ.pop('CRM_CHANNEL_SERVICE', None)
    try:
        config = Settings.model_validate(value)
        if config.service != channel:
            raise ValueError('Configuration belongs to another channel')
        if config.database_url.get_secret_value() != f'sqlite:///var/lib/{channel}/queue.db':
            raise ValueError('Adoption requires the channel queue at its managed path; migrate durable state explicitly')
        return config
    except (ValueError, TypeError):
        raise ValueError('Invalid protected channel configuration or managed queue path') from None
    finally:
        if previous is not None:
            os.environ['CRM_CHANNEL_SERVICE'] = previous


def guided_configuration(channel, ask=input, secret=getpass.getpass):
    value = json.loads((ROOT / 'deploy' / (channel + '.example.json')).read_text())
    value['odoo_url'] = ask('Callcenter Odoo HTTPS URL: ').strip()
    value['odoo_database'] = ask('Callcenter database: ').strip()
    value['odoo_key'] = secret('Scoped service-to-Odoo API key: ').strip()
    if channel == 'fastelegram':
        value['accounts'] = {}
    else:
        code = ask('Existing account code (keep its identity): ').strip()
        account = next(iter(value['accounts'].values()))
        account['provider_account'] = ask('Provider account ID or website source UUID: ').strip()
        account['token'] = secret('Provider or website exchange credential: ').strip()
        if channel == 'fastwhatsapp':
            account['webhook_secret'] = secret('WhatsApp webhook application secret: ').strip()
            account['verify_token'] = secret('WhatsApp webhook verification token: ').strip()
        if channel == 'fastecommerce':
            account['website_url'] = ask('Ecommerce HTTPS URL: ').strip()
            account['website_database'] = ask('Ecommerce database: ').strip()
            account['odoo_key'] = value['odoo_key']
        if not code or len(code) > 100:
            raise ValueError('A stable account code is required')
        value['accounts'] = {code: account}
    value['diagnostics_token'] = secrets.token_urlsafe(32)
    validate_configuration(channel, value)
    return value


class Installer:
    def __init__(self, root=Path('/'), runner=subprocess.run, readiness=None):
        self.root = Path(root)
        self.runner = runner
        self.readiness = readiness or self.wait_ready
        self.base = self.path('/opt/crm-channels')

    def path(self, absolute):
        return self.root / str(absolute).lstrip('/')

    def run(self, *arguments):
        return self.runner(list(map(str, arguments)), check=True, capture_output=True, text=True)

    def state(self):
        path = self.base / 'installation.json'
        return json.loads(path.read_text()) if path.exists() else {'channels': {}, 'previous': None}

    def save(self, state):
        descriptor, name = tempfile.mkstemp(prefix='.installation-', dir=self.base)
        os.close(descriptor)
        path = Path(name)
        try:
            path.write_text(json.dumps(state, indent=2) + '\n')
            with path.open('rb') as stream:
                os.fsync(stream.fileno())
            path.replace(self.base / 'installation.json')
        finally:
            path.unlink(missing_ok=True)

    def prepare_release(self, source):
        source, manifest, identity = checked_release(source)
        destination = self.base / 'releases' / identity
        if destination.exists():
            if (destination / '.complete').read_text().strip() != identity:
                raise ValueError('Prepared release is incomplete')
            _, _, prepared_identity = checked_release(destination)
            if prepared_identity != identity:
                raise ValueError('Prepared release manifest changed')
            return destination
        destination.parent.mkdir(parents=True, exist_ok=True)
        self.base.chmod(0o755)
        destination.parent.chmod(0o755)
        destination.mkdir(mode=0o700)
        temporary = destination
        try:
            for name in manifest:
                target = temporary / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source / name, target)
                target.chmod(0o644)
            shutil.copyfile(source / 'artifacts.json', temporary / 'artifacts.json')
            self.run(sys.executable, '-m', 'venv', temporary / 'venv')
            self.run(temporary / 'venv/bin/python', '-m', 'pip', 'install', '-r', temporary / 'requirements.lock')
            wheels = sorted(temporary.glob('*.whl'))
            if len(wheels) != 4:
                raise ValueError('A complete shared release with all channel adapters is required')
            self.run(temporary / 'venv/bin/python', '-m', 'pip', 'install', '--no-deps', *wheels)
            (temporary / '.complete').write_text(identity + '\n')
            for path in temporary.rglob('*'):
                if not path.is_symlink():
                    path.chmod(0o755 if path.is_dir() or path.stat().st_mode & 0o111 else 0o644)
            temporary.chmod(0o755)
            return destination
        except BaseException:
            shutil.rmtree(temporary)
            raise

    def switch(self, release):
        release = Path(release).resolve()
        if release.parent != (self.base / 'releases').resolve() or not (release / '.complete').is_file():
            raise ValueError('Only a prepared managed release can be selected')
        venv = self.base / 'venv'
        if (venv.exists() or venv.is_symlink()) and (not venv.is_symlink() or os.readlink(venv) != 'current/venv'):
            raise ValueError('Managed virtual environment path is occupied')
        temporary = self.base / '.current-next'
        if temporary.exists() or temporary.is_symlink():
            raise ValueError('Another release switch is pending')
        temporary.symlink_to(release)
        temporary.replace(self.base / 'current')
        venv = self.base / 'venv'
        if not venv.is_symlink():
            if venv.exists():
                raise ValueError('Managed virtual environment path is occupied')
            venv.symlink_to('current/venv')

    def install(self, channel, source, configuration, port=None, auth_configuration=None):
        config = validate_configuration(channel, configuration)
        port = port or CHANNELS[channel]
        state = self.state()
        if channel in state['channels']:
            raise ValueError('Channel is already managed; use check or upgrade')
        if not 1024 <= port <= 65535 or port in [item['port'] for item in state['channels'].values()]:
            raise ValueError('Select an unused channel port')
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', port))
        directory = self.path('/etc/' + channel)
        if channel == 'fastwhatsapp':
            auth_path = directory / 'auth.json'
            if auth_path.is_symlink():
                raise ValueError('Authentication configuration cannot be a symlink')
            existing_auth = json.loads(auth_path.read_text()) if auth_path.exists() else None
            if existing_auth is not None and auth_configuration is not None and existing_auth != auth_configuration:
                raise ValueError('Existing authentication identities and credentials must be retained')
            auth_value = existing_auth if existing_auth is not None else auth_configuration or {'enabled': False, 'sources': {}}
            try:
                from channel_transport.auth_config import AuthSettings
                from channel_transport.channel_registry import bindings
            except ImportError:
                from app.auth_config import AuthSettings
                from app.channel_registry import bindings
            try:
                bindings(config, AuthSettings.model_validate(auth_value))
            except (ValueError, TypeError):
                raise ValueError('Invalid protected authentication configuration') from None
        release = self.prepare_release(source)
        self.base.mkdir(parents=True, exist_ok=True)
        current = self.base / 'current'
        if current.exists() and current.resolve() != release:
            raise ValueError('Additional channels must use the current shared release')
        self.run('systemd-sysusers', '--inline', f'u {channel} - "{channel} transport" /var/lib/{channel}')
        identity = pwd.getpwnam(channel)
        if identity.pw_uid == 0:
            raise ValueError('Channels require dedicated non-root system users')
        directory = self.path('/etc/' + channel)
        state_directory = self.path('/var/lib/' + channel)
        for path in (directory, state_directory):
            path.mkdir(mode=0o700, parents=True, exist_ok=True)
            if path.is_symlink():
                raise ValueError('Managed channel directories cannot be symlinks')
            path.chmod(0o700)
            os.chown(path, identity.pw_uid, identity.pw_gid)
        target = directory / 'config.json'
        if target.is_symlink():
            raise ValueError('Managed configuration cannot be a symlink')
        if target.exists():
            existing = json.loads(target.read_text())
            validate_configuration(channel, existing)
            if existing != configuration:
                raise ValueError('Existing identities and credentials must be adopted without replacement')
        else:
            private_json(target, configuration)
        target.chmod(0o600)
        os.chown(target, identity.pw_uid, identity.pw_gid)
        if channel == 'fastwhatsapp':
            if existing_auth is None:
                private_json(auth_path, auth_value)
            auth_path.chmod(0o600)
            os.chown(auth_path, identity.pw_uid, identity.pw_gid)
        environment = directory / 'runtime.env'
        if environment.is_symlink() or (environment.exists() and environment.read_text() != f'CRM_CHANNEL_PORT={port}\n'):
            raise ValueError('Existing runtime environment requires explicit adoption')
        if not environment.exists():
            descriptor = os.open(environment, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(descriptor, 'w') as stream:
                stream.write(f'CRM_CHANNEL_PORT={port}\n')
        os.chown(environment, identity.pw_uid, identity.pw_gid)
        units = self.path('/etc/systemd/system')
        units.mkdir(parents=True, exist_ok=True)
        for template in (release / 'deploy').glob('crm-channel*'):
            target_unit = units / template.name
            if target_unit.is_symlink() or (target_unit.exists() and target_unit.read_bytes() != template.read_bytes()):
                raise ValueError('Existing shared service template differs')
            shutil.copyfile(template, target_unit)
        if channel == 'fastelegram':
            override_directory = units / 'crm-channel@fastelegram.service.d'
            override_directory.mkdir(exist_ok=True)
            override = override_directory / 'pairing.conf'
            content = '[Service]\nReadWritePaths=/etc/fastelegram\n'
            if override.is_symlink() or (override.exists() and override.read_text() != content):
                raise ValueError('Existing FastTelegram service override differs')
            override.write_text(content)
        if not current.exists():
            self.switch(release)
        state['channels'][channel] = {'port': port}
        self.save(state)
        self.run('systemctl', 'daemon-reload')
        return {'channel': channel, 'installed': True, 'activated': False, 'schema_initialized': False}

    def wait_ready(self, channel, port, timeout=45):
        config = json.loads(self.path('/etc/' + channel + '/config.json').read_text())
        request = urllib.request.Request(f'http://127.0.0.1:{port}/diagnostics',
            headers={'Authorization': 'Bearer ' + config['diagnostics_token']})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                with opener.open(request, timeout=3) as response:
                    value = json.load(response)
                identities = {code: {'provider': account['provider'], 'provider_account': account['provider_account']}
                              for code, account in config['accounts'].items()}
                if value.get('service') == channel and value.get('accounts') == identities and value.get('loops') and all(item['healthy'] for item in value['loops'].values()):
                    return
            except (OSError, ValueError, KeyError):
                pass
            time.sleep(.5)
        raise RuntimeError('Channel readiness deadline exceeded: ' + channel)

    def upgrade(self, source=None, rollback=False):
        state = self.state()
        previous = (self.base / 'current').resolve(strict=True)
        target = Path(state['previous']) if rollback and state.get('previous') else self.prepare_release(source) if not rollback else None
        if target is None:
            raise ValueError('No prior application release is available')
        if target.resolve() == previous:
            raise ValueError('Requested release is already current')
        checked_release(previous)
        checked_release(target)
        for template in (target / 'deploy').glob('crm-channel*'):
            if self.path('/etc/systemd/system/' + template.name).read_bytes() != template.read_bytes():
                raise ValueError('Service-template changes require an explicit installation step')
        active = []
        for channel in state['channels']:
            unit = 'crm-channel@' + channel + '.service'
            result = self.runner(['systemctl', 'is-active', '--quiet', unit], capture_output=True, text=True)
            if result.returncode == 0:
                active.append(channel)
        for channel in active:
            self.run('systemctl', 'start', 'crm-channel-backup@' + channel + '.service')
        stopped = []
        try:
            for channel in active:
                self.run('systemctl', 'stop', 'crm-channel@' + channel + '.service')
                stopped.append(channel)
            self.switch(target)
            for channel in active:
                self.run('systemctl', 'start', 'crm-channel@' + channel + '.service')
                self.readiness(channel, state['channels'][channel]['port'])
        except BaseException:
            for channel in stopped:
                self.run('systemctl', 'stop', 'crm-channel@' + channel + '.service')
            self.switch(previous)
            for channel in stopped:
                self.run('systemctl', 'start', 'crm-channel@' + channel + '.service')
                self.readiness(channel, state['channels'][channel]['port'])
            raise
        state['previous'] = str(previous)
        self.save(state)
        return {'upgraded': list(state['channels']), 'restarted': active, 'schema_changed': False}

    def check(self, channel_name=None):
        state = self.state()
        results = {}
        if channel_name and channel_name not in state['channels']:
            raise ValueError('Channel is not installed: ' + channel_name)
        for channel, item in state['channels'].items():
            if channel_name and channel != channel_name:
                continue
            path = self.path('/etc/' + channel + '/config.json')
            if path.stat().st_mode & 0o077:
                raise ValueError('Configuration permissions are not private')
            validate_configuration(channel, json.loads(path.read_text()))
            active = self.runner(['systemctl', 'show', '--property=ActiveState', '--value', 'crm-channel@' + channel + '.service'],
                                 capture_output=True, text=True)
            if active.returncode == 0 and active.stdout.strip() == 'inactive':
                results[channel] = 'configured_inactive'
            elif active.returncode == 0 and active.stdout.strip() == 'active':
                self.readiness(channel, item['port'])
                results[channel] = 'ready'
            else:
                raise RuntimeError('Cannot determine channel service state: ' + channel)
        return results


def main():
    os.umask(0o022)
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=('install', 'check', 'status', 'upgrade', 'rollback'))
    parser.add_argument('--channel', choices=CHANNELS)
    parser.add_argument('--release', type=Path)
    parser.add_argument('--adopt-config', type=Path)
    parser.add_argument('--adopt-auth', type=Path)
    parser.add_argument('--port', type=int)
    args = parser.parse_args()
    if os.geteuid() != 0:
        parser.error('Run host installation and status as root; no service credentials are printed')
    installer = Installer()
    try:
        import channel_transport.config
    except ImportError:
        prepared = installer.prepare_release(args.release) if args.release else (installer.base / 'current').resolve(strict=True)
        python = prepared / 'venv/bin/python'
        if Path(sys.prefix).resolve() == (prepared / 'venv').resolve():
            raise RuntimeError('Prepared release is missing channel dependencies')
        os.execv(python, [str(python), str(Path(__file__).resolve()), *sys.argv[1:]])
    if args.command == 'install':
        if not args.channel or not args.release:
            parser.error('Installation requires --channel and --release')
        if args.adopt_config:
            if args.adopt_config.stat().st_mode & 0o077:
                parser.error('Adopted configuration must be private')
            configuration = json.loads(args.adopt_config.read_text())
        else:
            configuration = guided_configuration(args.channel)
        auth_configuration = None
        if args.adopt_auth:
            if args.channel != 'fastwhatsapp' or args.adopt_auth.stat().st_mode & 0o077:
                parser.error('Authentication adoption requires WhatsApp and a private configuration file')
            auth_configuration = json.loads(args.adopt_auth.read_text())
        result = installer.install(args.channel, args.release, configuration, args.port, auth_configuration)
    elif args.command in ('check', 'status'):
        result = installer.check(args.channel)
    elif args.command == 'upgrade':
        if not args.release:
            parser.error('Upgrade requires --release')
        result = installer.upgrade(args.release)
    else:
        result = installer.upgrade(rollback=True)
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
