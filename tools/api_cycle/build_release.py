import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = Path('/tmp/api-cycle-release')
BASES = {'central': ROOT, 'branch': Path('/opt/odoo19/custom-addons-branch19')}
MODULES = {
    'central': ('ab_central_sync',),
    'branch': ('ab_branch_gateway', 'ab_branch_sync', 'ab_odoo_connect', 'ab_odoo_replication'),
}


def copy_module(source, destination):
    shutil.copytree(source, destination, ignore=shutil.ignore_patterns('__pycache__', '*.pyc', 'tests', 'demo'))


def build():
    for role, base in BASES.items():
        for module in MODULES[role]:
            if not (base / module / '__manifest__.py').is_file():
                raise RuntimeError('Missing %s source module: %s' % (role, module))
    for role, base in BASES.items():
        destination = OUTPUT / role
        if destination.exists():
            shutil.rmtree(destination)
        destination.mkdir(parents=True, exist_ok=True)
        for module in MODULES[role]:
            copy_module(base / module, destination / module)
    print('Release sources copied from their owning worktrees at', OUTPUT)


if __name__ == '__main__':
    build()
