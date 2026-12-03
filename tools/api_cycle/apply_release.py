import argparse
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path

RELEASE = Path('/tmp/api-cycle-release')
STATE = Path('/tmp/api-cycle-work/transfer.json')
BACKUP = Path('/tmp/api-cycle-work/source-backup')
TARGETS = {'branch': Path('/opt/odoo19/custom-addons-branch19')}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def prepare():
    changes = []
    for role, target_root in TARGETS.items():
        source_root = RELEASE / role
        for source in source_root.rglob('*'):
            if not source.is_file() or any(part in {'__pycache__', 'tests', 'demo'} for part in source.parts) or source.suffix == '.pyc':
                continue
            relative = source.relative_to(source_root)
            target = target_root / relative
            if not target.resolve().is_relative_to(target_root.resolve()):
                raise RuntimeError('Release target is outside its worktree')
            if digest(source) != digest(target):
                changes.append({'role': role, 'relative': str(relative), 'before': digest(target), 'after': digest(source)})
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(changes, indent=2))
    for role in TARGETS:
        print(role, sum(item['role'] == role for item in changes), 'source files prepared')


def apply():
    changes = json.loads(STATE.read_text())
    allowed_modules = {'ab_branch_gateway', 'ab_branch_sync', 'ab_odoo_connect', 'ab_odoo_replication'}
    for item in changes:
        if item.get('role') not in TARGETS:
            raise RuntimeError('Only Branch19 transfers are supported; regenerate the transfer plan')
        relative = Path(item['relative'])
        if relative.is_absolute() or '..' in relative.parts or not relative.parts or relative.parts[0] not in allowed_modules:
            raise RuntimeError('Invalid Branch19 module path')
        target_root = TARGETS[item['role']].resolve()
        if not (target_root / relative).resolve().is_relative_to(target_root):
            raise RuntimeError('Release target is outside Branch19')
    for item in changes:
        source = RELEASE / item['role'] / item['relative']
        target = TARGETS[item['role']] / item['relative']
        if digest(target) != item['before'] or digest(source) != item['after']:
            raise RuntimeError('Source or worktree changed after release preparation: ' + item['relative'])
    def priority(item):
        path = Path(item['relative'])
        return (90 if path.name == '__manifest__.py' else 80 if path.name == '__init__.py' else 30 if path.name == 'ab_odoo_connect.py' else 20, item['relative'])
    for item in sorted(changes, key=priority):
        source = RELEASE / item['role'] / item['relative']
        target = TARGETS[item['role']] / item['relative']
        if target.exists():
            backup = BACKUP / item['role'] / item['relative']
            backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, backup)
        target.parent.mkdir(parents=True, exist_ok=True)
        mode = target.stat().st_mode & 0o777 if target.exists() else 0o644
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as handle:
            handle.write(source.read_bytes())
            temporary = Path(handle.name)
        temporary.chmod(mode)
        os.replace(temporary, target)
    for item in changes:
        assert digest(TARGETS[item['role']] / item['relative']) == item['after']
    print('Applied and verified', len(changes), 'source files; existing files backed up at', BACKUP)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    apply() if args.apply else prepare()
