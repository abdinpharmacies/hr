"""Local regression tests; no SSH, Odoo, or private commands.py execution.

Run: python3 -m unittest discover -s z_tools/tests -v
"""
import importlib.util
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from types import ModuleType
import unittest
from unittest.mock import patch
import uuid


spec = importlib.util.spec_from_file_location(
    'update_runner', Path(__file__).resolve().parents[1] / 'loop_ssh_commands.py'
)
runner = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {'commands': ModuleType('commands')}):
    spec.loader.exec_module(runner)


@unittest.skipUnless(all(shutil.which(tool) for tool in ('bash', 'tmux', 'git')), 'requires bash, tmux, git')
class UpdatePermissionsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='update-permissions-')
        self.root = Path(self.temp.name)
        self.socket = 'update-permissions-' + uuid.uuid4().hex
        self.tmux = shutil.which('tmux')

    def tearDown(self):
        subprocess.run([self.tmux, '-L', self.socket, 'kill-server'], capture_output=True)
        self.temp.cleanup()

    def execute_update(self, script):
        prefix = f'tmux() {{ {shlex.quote(self.tmux)} -L {self.socket} -f /dev/null "$@"; }}\n'
        command = runner.build_remote_command(script).replace(
            'updates_dir="$HOME/updates"', 'updates_dir=' + shlex.quote(str(self.root / 'updates'))
        )
        result = subprocess.run(['bash', '-s'], input=prefix + command, text=True, capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        metadata = runner.extract_summary_data(result.stdout)[1]
        status_path = Path(metadata['update_status'][-1])
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            status = dict(line.split('=', 1) for line in status_path.read_text().splitlines())
            if status.get('state') in ('failed', 'succeeded'):
                break
            time.sleep(0.05)
        else:
            self.fail('Update did not finish')
        for key, mode in (('update_script', 0o700), ('update_log', 0o600), ('update_status', 0o600)):
            path = Path(metadata[key][-1])
            self.assertEqual(path.stat().st_mode & 0o777, mode, str(path))
        self.assertEqual(status_path.parent.stat().st_mode & 0o777, 0o700)
        return status

    def test_git_checkout_files_are_readable_and_history_stays_private(self):
        repo = self.root / 'addons'
        subprocess.run(['git', 'init', '-q', str(repo)], check=True)
        addon = repo / 'example_addon'
        addon.mkdir()
        manifest = addon / '__manifest__.py'
        manifest.write_text("{'installable': True}\n")
        subprocess.run(['git', '-C', str(repo), 'add', 'example_addon'], check=True)
        manifest.unlink()
        addon.rmdir()
        status = self.execute_update(
            'set -e\ngit -C ' + shlex.quote(str(repo)) + ' checkout-index -f --all\n'
        )
        self.assertEqual(status['state'], 'succeeded')
        self.assertEqual(manifest.stat().st_mode & 0o777, 0o644)
        self.assertEqual(addon.stat().st_mode & 0o777, 0o755)

    def test_failure_preserves_exit_code_and_stops_later_commands(self):
        marker = self.root / 'should-not-exist'
        status = self.execute_update('set -e\n(exit 17)\ntouch ' + shlex.quote(str(marker)))
        self.assertEqual(status['state'], 'failed')
        self.assertEqual(status['exit_code'], '17')
        self.assertEqual(status['script_exit_code'], '17')
        self.assertEqual(status['log_exit_code'], '0')
        self.assertFalse(marker.exists())


if __name__ == '__main__':
    unittest.main()
