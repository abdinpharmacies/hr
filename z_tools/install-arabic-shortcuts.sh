#!/usr/bin/env bash
# Self-contained installer. Run as your desktop user, without sudo.
set -eu
if ! command -v python3 >/dev/null 2>&1; then
    echo 'Install Python 3 first (package python3 on Mint/Ubuntu).' >&2
    exit 1
fi
exec python3 - "${BASH_SOURCE[0]}" "$@" <<'ARABIC_SHORTCUTS_PYTHON'
# BEGIN PYTHON PAYLOAD
#!/usr/bin/python3
"""Portable, user-local Arabic Ctrl shortcuts for X11. No third-party Python modules."""
import ctypes as C
import fcntl
from itertools import product
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

CONFIG = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config')
if not CONFIG.is_absolute():
    CONFIG = Path.home() / '.config'
ROOT = CONFIG / 'xkb/arabic-shortcuts'
LOADER = ROOT / 'loader.py'
AUTOSTART = CONFIG / 'autostart/arabic-shortcuts.desktop'
TYPE = 'ARABIC_CTRL_LATIN'
KEYS = dict(zip(
    [f'AD{i:02}' for i in range(1, 11)] +
    [f'AC{i:02}' for i in range(1, 10)] +
    [f'AB{i:02}' for i in range(1, 8)],
    'qwertyuiopasdfghjklzxcvbnm'))
STOP = threading.Event()


def group_names(keymap):
    groups = []
    for number, name in re.findall(r'name\[group(\d+)\]\s*=\s*"([^"]*)";', keymap, re.I):
        groups.append((int(number), name))
    return sorted(groups)


def key_body(keymap, key):
    match = re.search(rf'    key <{key}>\s*\{{(.*?)\n    \}};', keymap, re.S)
    if not match:
        raise RuntimeError(f'Missing key {key}')
    return match[1]


def symbols_for_group(body, group):
    match = re.search(rf'symbols\[Group{group}\]\s*=\s*\[([^]]+)\]', body, re.I)
    if not match:
        return None
    return [value.strip() for value in match[1].split(',')]


def arabic_groups(keymap):
    groups = [number for number, name in group_names(keymap) if 'arabic' in name.lower()]
    if not groups:
        raise RuntimeError('No Arabic layout group detected.')
    return groups


def latin_source_group(keymap):
    groups = group_names(keymap)
    if not groups:
        raise RuntimeError('No keyboard layout groups detected.')
    for group, _name in groups:
        for key, letter in KEYS.items():
            values = symbols_for_group(key_body(keymap, key), group)
            if not values or values[:2] != [letter, letter.upper()]:
                break
        else:
            return group
    raise RuntimeError('No US/QWERTY Latin layout group detected.')


def atomic(path, text):
    fd, temporary = tempfile.mkstemp(prefix='.' + path.name, dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as stream:
            stream.write(text)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def capture():
    result = subprocess.run(['xkbcomp', '-w', '0', '-xkb', os.environ['DISPLAY'], '-'],
                            capture_output=True, text=True, timeout=15)
    if result.returncode:
        raise RuntimeError('Cannot read the X11 keyboard: ' + result.stderr.strip())
    return result.stdout


def transform(base):
    if TYPE in base:
        raise RuntimeError('Custom type already present; refusing to duplicate it')
    targets = arabic_groups(base)
    source = latin_source_group(base)
    # Preserve the original four Arabic levels; add two Latin Ctrl levels.
    definition = f'    type "{TYPE}" {{\n'
    definition += '        modifiers = Shift+Control+LevelThree+Lock;\n'
    from itertools import product
    for control, altgr, shift, caps in product((False, True), repeat=4):
        modifiers = [name for flag, name in ((shift, 'Shift'), (control, 'Control'),
                                             (altgr, 'LevelThree'), (caps, 'Lock')) if flag]
        combination = '+'.join(modifiers) or 'None'
        level = (5 if control else (3 if altgr else 1)) + int(shift)
        definition += f'        map[{combination}] = Level{level};\n'
        # Caps Lock does not change shortcuts; Ctrl and Shift remain unconsumed.
        preserved = [name for name in modifiers if name != 'Lock'] if control else (['Lock'] if caps else [])
        if preserved:
            definition += f"        preserve[{combination}] = {'+'.join(preserved)};\n"
    for index, name in enumerate(('Arabic', 'Arabic Shift', 'Arabic AltGr', 'Arabic Shift AltGr', 'Latin Ctrl', 'Latin Ctrl Shift'), 1):
        definition += f'        level_name[Level{index}] = "{name}";\n'
    definition += '    };\n'
    base, count = re.subn(r'(xkb_types[^\n]*\{\n\s*virtual_modifiers[^;]+;\n)', lambda m: m[1] + definition, base, count=1)
    if count != 1:
        raise RuntimeError('Could not locate XKB types')
    for key, letter in KEYS.items():
        pattern = rf'(    key <{key}>\s*\{{)(.*?)(\n    \}};)'
        def replace(match):
            body = match[2]
            latin = symbols_for_group(body, source)
            if not latin or latin[:2] != [letter, letter.upper()]:
                raise RuntimeError(f'Expected US/QWERTY symbols for {key} in group {source}')
            for target in targets:
                body, n = re.subn(rf'type\[group{target}\]\s*=\s*"FOUR_LEVEL"',
                                  f'type[group{target}]= "{TYPE}"', body, flags=re.I)
                if n != 1:
                    raise RuntimeError(f'Arabic group {target} has unexpected key/type shape for {key}')
                def symbols(m):
                    values = [x.strip() for x in m[1].split(',')]
                    if len(values) != 4:
                        raise RuntimeError(f'Arabic group {target} has unexpected symbols shape for {key}')
                    return f'symbols[Group{target}]= [ ' + ', '.join(values + latin[:2]) + ' ]'
                body, n = re.subn(rf'symbols\[Group{target}\]\s*=\s*\[([^]]+)\]', symbols, body, flags=re.I)
                if n != 1:
                    raise RuntimeError(f'Missing Arabic symbols for {key} in group {target}')
            return match[1] + body + match[3]
        base, count = re.subn(pattern, replace, base, count=1, flags=re.S)
        if count != 1:
            raise RuntimeError(f'Missing key {key}')
    return base


class State(C.Structure):
    _fields_ = [('group', C.c_ubyte), ('locked_group', C.c_ubyte),
                ('base_group', C.c_ushort), ('latched_group', C.c_ushort)] + [
                    (name, C.c_ubyte) for name in (
                        'mods', 'base_mods', 'latched_mods', 'locked_mods', 'compat_state',
                        'grab_mods', 'compat_grab_mods', 'lookup_mods', 'compat_lookup_mods')
                ] + [('ptr_buttons', C.c_ushort)]


def load(path):
    x11 = C.CDLL('libX11.so.6')
    x11.XOpenDisplay.argtypes = [C.c_char_p]
    x11.XOpenDisplay.restype = C.c_void_p
    x11.XkbGetState.argtypes = [C.c_void_p, C.c_uint, C.POINTER(State)]
    x11.XkbLockGroup.argtypes = [C.c_void_p, C.c_uint, C.c_uint]
    x11.XkbLockModifiers.argtypes = [C.c_void_p, C.c_uint, C.c_uint, C.c_uint]
    x11.XSync.argtypes = [C.c_void_p, C.c_int]
    x11.XCloseDisplay.argtypes = [C.c_void_p]
    display = x11.XOpenDisplay(None)
    if not display:
        raise RuntimeError('Cannot open X11 display')
    try:
        state = State()
        for _ in range(50):
            if x11.XkbGetState(display, 0x100, C.byref(state)) != 0:
                raise RuntimeError('Cannot read XKB state')
            if not (state.base_mods or state.latched_mods or state.base_group or state.latched_group):
                break
            time.sleep(0.1)
        else:
            raise RuntimeError('Modifiers held; retry after releasing them')
        try:
            subprocess.run(['xkbcomp', '-w', '0', str(path), os.environ['DISPLAY']], check=True)
        finally:
            x11.XkbLockGroup(display, 0x100, state.locked_group)
            x11.XkbLockModifiers(display, 0x100, 255, state.locked_mods)
            x11.XSync(display, False)
    finally:
        x11.XCloseDisplay(display)


def validate(original, candidate, verbose=False, shortcuts=True):
    groups = [number for number, _name in group_names(original)]
    if not groups:
        raise RuntimeError('No keyboard layout groups detected.')
    target_groups = set(arabic_groups(original))
    lib = C.CDLL('libxkbcommon.so.0')
    pointer = C.c_void_p
    uint = C.c_uint
    def bind(name, result, *arguments):
        function = getattr(lib, name)
        function.restype = result
        function.argtypes = list(arguments)
        return function
    context_new = bind('xkb_context_new', pointer, uint)
    context_free = bind('xkb_context_unref', None, pointer)
    log_level = bind('xkb_context_set_log_level', None, pointer, C.c_int)
    keymap_new = bind('xkb_keymap_new_from_string', pointer, pointer, C.c_char_p, C.c_int, uint)
    keymap_free = bind('xkb_keymap_unref', None, pointer)
    state_new = bind('xkb_state_new', pointer, pointer)
    state_free = bind('xkb_state_unref', None, pointer)
    update = bind('xkb_state_update_mask', uint, pointer, uint, uint, uint, uint, uint, uint)
    symbol = bind('xkb_state_key_get_one_sym', uint, pointer, uint)
    consumed = bind('xkb_state_key_get_consumed_mods2', uint, pointer, uint, C.c_int)
    mod_index = bind('xkb_keymap_mod_get_index', uint, pointer, C.c_char_p)
    keycode = bind('xkb_keymap_key_by_name', uint, pointer, C.c_char_p)
    context = context_new(0)
    log_level(context, 20)
    maps, states = [], []
    try:
        for text in (original, candidate):
            keymap = keymap_new(context, text.encode(), 1, 0)
            if not keymap:
                raise RuntimeError('libxkbcommon rejected keymap')
            maps.append(keymap)
            states.append(state_new(keymap))
        letters = {keycode(maps[1], name.encode()): letter for name, letter in KEYS.items()}
        masks = [{name: 1 << mod_index(keymap, name.encode()) for name in ('Shift', 'Control', 'Lock', 'Mod1', 'Mod4', 'Mod5')}
                 for keymap in maps]
        checks = 0
        for group, shift, ctrl, caps, alt, superkey, altgr in product(range(max(groups)), *((False, True),) * 6):
            for state, mods in zip(states, masks):
                depressed = sum(mods[name] for flag, name in ((shift, 'Shift'), (ctrl, 'Control'),
                                      (alt, 'Mod1'), (superkey, 'Mod4'), (altgr, 'Mod5')) if flag)
                update(state, depressed, 0, mods['Lock'] if caps else 0, 0, 0, group)
            for code in range(8, 256):
                if shortcuts and group + 1 in target_groups and ctrl and code in letters:
                    expected = ord(letters[code].upper() if shift else letters[code])
                    actual = symbol(states[1], code)
                    if actual != expected:
                        raise RuntimeError(f'Wrong Ctrl symbol at keycode {code}: {actual:x} != {expected:x}')
                    required = masks[1]['Control'] | (masks[1]['Shift'] if shift else 0)
                    for mode in (0, 1):
                        if consumed(states[1], code, mode) & required:
                            raise RuntimeError(f'Ctrl/Shift consumed at keycode {code}, mode {mode}')
                elif symbol(states[0], code) != symbol(states[1], code):
                    raise RuntimeError(f'Unintended symbol change at keycode {code}, group {group}, modifiers {(shift, ctrl, caps, alt, superkey, altgr)}')
                if not shortcuts:
                    for mode in (0, 1):
                        if consumed(states[0], code, mode) != consumed(states[1], code, mode):
                            raise RuntimeError(f'Unintended modifier consumption change at keycode {code}')
                checks += 1
        if verbose:
            print(f'Passed {checks} key/modifier comparisons across {max(groups)} layout group(s).')
            print('All detected Arabic Ctrl and Ctrl+Shift letter mappings passed, including modifier preservation.')
            print('Normal Arabic, Shift/AltGr, English, and other layout keys retain their original symbols.')
    finally:
        for state in states:
            state_free(state)
        for keymap in maps:
            keymap_free(keymap)
        context_free(context)


def session_check():
    if os.environ.get('XDG_SESSION_TYPE', '').lower() == 'wayland' or os.environ.get('WAYLAND_DISPLAY'):
        raise RuntimeError('Wayland is unsupported. Use an X11 login session; XWayland does not control the desktop keymap.')
    if not os.environ.get('DISPLAY'):
        raise RuntimeError('No X11 display. Run this from a terminal inside your X11 desktop.')
    lib = C.CDLL('libX11.so.6')
    lib.XOpenDisplay.argtypes = [C.c_char_p]
    lib.XOpenDisplay.restype = C.c_void_p
    lib.XQueryExtension.argtypes = [C.c_void_p, C.c_char_p, C.POINTER(C.c_int), C.POINTER(C.c_int), C.POINTER(C.c_int)]
    lib.XCloseDisplay.argtypes = [C.c_void_p]
    display = lib.XOpenDisplay(None)
    if not display:
        raise RuntimeError('Cannot connect to the X11 display; run as the logged-in desktop user.')
    try:
        opcode, event, error = C.c_int(), C.c_int(), C.c_int()
        if lib.XQueryExtension(display, b'XWAYLAND', C.byref(opcode), C.byref(event), C.byref(error)):
            raise RuntimeError('XWayland detected. This installer requires a native X11 session.')
    finally:
        lib.XCloseDisplay(display)


def dependencies():
    missing = []
    if not shutil.which('xkbcomp'):
        missing.append('xkbcomp (package x11-xkb-utils on Mint/Ubuntu)')
    for library, package in [('libX11.so.6', 'libx11-6'), ('libxkbcommon.so.0', 'libxkbcommon0')]:
        try:
            lib = C.CDLL(library)
            if package == 'libxkbcommon0':
                getattr(lib, 'xkb_state_key_get_consumed_mods2')
        except (OSError, AttributeError):
            missing.append(library + ' (package ' + package + ')')
    if missing:
        raise RuntimeError('Install these dependencies and retry: ' + ', '.join(missing))


def compile_check(candidate):
    with tempfile.TemporaryDirectory(prefix='arabic-shortcuts-check-') as temporary:
        source = Path(temporary) / 'candidate.xkb'
        source.write_text(candidate)
        subprocess.run(['xkbcomp', '-w', '0', '-xkm', str(source), str(Path(temporary) / 'candidate.xkm')],
                       check=True, timeout=15)


def prepare(verbose=False):
    current = capture()
    if TYPE in current:
        backup = ROOT / 'last-base.xkb'
        if not backup.exists():
            raise RuntimeError('An existing Arabic Ctrl mapping is active without this installer\'s backup. Disable that installation first.')
        base = backup.read_text()
        validate(base, current, verbose=verbose)
    else:
        base = current
    candidate = transform(base)
    validate(base, candidate, verbose=verbose)
    compile_check(candidate)
    return base, candidate


def apply():
    with (ROOT / 'apply.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not (ROOT / 'enabled').exists() or STOP.is_set():
            return
        current = capture()
        if TYPE in current:
            validate((ROOT / 'last-base.xkb').read_text(), current)
            return
        candidate = transform(current)
        validate(current, candidate)
        compile_check(candidate)
        if not (ROOT / 'original.xkb').exists():
            atomic(ROOT / 'original.xkb', current)
        atomic(ROOT / 'last-base.xkb', current)
        atomic(ROOT / 'candidate.xkb', candidate)
        try:
            load(ROOT / 'candidate.xkb')
            validate(current, capture())
        except Exception:
            load(ROOT / 'last-base.xkb')
            raise
        atomic(ROOT / 'active.xkb', candidate)
        print('English Ctrl and Ctrl+Shift letter shortcuts loaded.', flush=True)


def watch():
    session_check()
    with (ROOT / 'watch.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        signal.signal(signal.SIGTERM, lambda *_: STOP.set())
        signal.signal(signal.SIGINT, lambda *_: STOP.set())
        atomic(ROOT / 'watch.pid', str(os.getpid()))
        try:
            previous_error = None
            while (ROOT / 'enabled').exists() and not STOP.is_set():
                try:
                    apply()
                    previous_error = None
                except Exception as error:
                    if str(error) != previous_error:
                        print(f'{time.ctime()}: {error}', file=sys.stderr, flush=True)
                        previous_error = str(error)
                STOP.wait(10)
        finally:
            (ROOT / 'watch.pid').unlink(missing_ok=True)


def stop_watcher():
    (ROOT / 'enabled').unlink(missing_ok=True)
    pidfile = ROOT / 'watch.pid'
    if pidfile.exists():
        try:
            pid = int(pidfile.read_text())
            proc = Path('/proc') / str(pid)
            command = (proc / 'cmdline').read_bytes().split(b'\0')
            if proc.stat().st_uid == os.getuid() and os.fsencode(LOADER) in command and b'watch' in command:
                os.kill(pid, signal.SIGTERM)
        except (ProcessLookupError, FileNotFoundError, ValueError):
            pass
    # Wait for the singleton lock, including a watcher which is still starting.
    with (ROOT / 'watch.lock').open('a') as lock:
        deadline = time.monotonic() + 20
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() > deadline:
                    raise RuntimeError('Watcher has not stopped yet; retry in a few seconds.')
                time.sleep(0.1)


def desktop_quote(value):
    # Desktop Exec has both string escaping and command-line quoting layers.
    value = str(value).replace('%', '%%')
    value = ''.join('\\' + c if c in '\\"`$' else c for c in value)
    return '"' + value.replace('\\', '\\\\') + '"'


def start_watcher():
    with (ROOT / 'loader.log').open('a') as log:
        process = subprocess.Popen([sys.executable, str(LOADER), 'watch'],
                                   stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                   start_new_session=True)
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError('Watcher exited; see ' + str(ROOT / 'loader.log'))
        if (ROOT / 'watch.pid').exists():
            return
        time.sleep(0.05)
    raise RuntimeError('Watcher did not start; see ' + str(ROOT / 'loader.log'))


def install(source):
    prepare(verbose=True)  # No configuration changes until compatibility is established.
    ROOT.mkdir(parents=True, exist_ok=True, mode=0o700)
    stop_watcher()
    atomic(LOADER, source)
    atomic(ROOT / 'enabled', 'enabled\n')
    try:
        apply()
        AUTOSTART.parent.mkdir(parents=True, exist_ok=True)
        atomic(AUTOSTART, '[Desktop Entry]\nType=Application\nName=Arabic English Ctrl shortcuts\n'
               'Comment=English Ctrl shortcuts while typing Arabic (X11 only)\n'
               f'Exec={desktop_quote(sys.executable)} {desktop_quote(LOADER)} watch\n'
               'Terminal=false\nStartupNotify=false\n')
        start_watcher()
    except Exception:
        uninstall()
        raise
    print('Enabled now and at desktop login. Keyboard resets are repaired in about 10 seconds.')
    print('Test Telegram: Ctrl + B/ﻻ. Test Calc: Ctrl + Shift + L/م.')
    print('Status: bash install-arabic-shortcuts.sh --status')
    print('Undo:   bash install-arabic-shortcuts.sh --uninstall')


def uninstall():
    if not ROOT.exists():
        print('Not installed.')
        return
    stop_watcher()
    AUTOSTART.unlink(missing_ok=True)
    with (ROOT / 'apply.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            session_check()
        except RuntimeError as error:
            print('Automatic loading disabled. No X11 map restored in this session: ' + str(error))
        else:
            current = capture()
            if TYPE in current:
                backup = ROOT / 'last-base.xkb'
                load(backup)
                restored = capture()
                if TYPE in restored:
                    raise RuntimeError('Restoration could not be verified; backup retained at ' + str(backup))
                validate(backup.read_text(), restored, shortcuts=False)
                print('Previous keyboard mapping restored.')
    for name in ('loader.py', 'candidate.xkb', 'active.xkb', 'watch.pid'):
        (ROOT / name).unlink(missing_ok=True)
    print('Uninstalled; backups and diagnostic logs retained at ' + str(ROOT))


def main():
    if __file__ == '<stdin>':
        installer = Path(sys.argv.pop(1)).resolve()
        source = installer.read_text().split('\n# BEGIN PYTHON PAYLOAD\n', 1)[1].split('\n# END PYTHON PAYLOAD\n', 1)[0] + '\n'
    else:
        source = Path(__file__).read_text()
    command = sys.argv[1] if len(sys.argv) == 2 else ('install' if len(sys.argv) == 1 else 'invalid')
    if command in ('--help', '-h'):
        print('Usage: bash install-arabic-shortcuts.sh [--check|--status|--uninstall]')
        print('Default: install and enable for this user. Requires X11, US first and standard Arabic second.')
        return
    if command not in ('install', '--check', '--status', '--uninstall', 'watch'):
        raise RuntimeError('Unknown option. Use --help.')
    if os.geteuid() == 0:
        raise RuntimeError('Run as your normal desktop user, without sudo.')
    dependencies()
    if command == '--uninstall':
        uninstall()
        return
    session_check()
    if command == 'install':
        install(source)
    elif command == '--check':
        prepare(verbose=True)
        print('Compatibility and X11 compilation passed. Keyboard unchanged.')
    elif command == '--status':
        print('Mapping active:', TYPE in capture())
        print('Login loading enabled:', AUTOSTART.exists() and (ROOT / 'enabled').exists())
    elif command == 'watch':
        watch()


if __name__ == '__main__':
    try:
        main()
    except (RuntimeError, OSError, subprocess.SubprocessError) as error:
        print('Arabic shortcuts: ' + str(error), file=sys.stderr)
        sys.exit(1)
# END PYTHON PAYLOAD
ARABIC_SHORTCUTS_PYTHON
