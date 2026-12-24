"""Shared helpers for the tools/sc2model scripts: locate the m3studio add-on, load .m3 files, read strings.

The StarCraft II model format (.m3) is read and written through the pure-Python module `io_m3.py` of the
m3studio Blender add-on (GPL-2.0, https://github.com/Solstice245/m3studio). m3studio is NOT part of this
repository: install it yourself (see DEPENDENCIES.md). This file only imports it; it contains no m3studio code.
"""
import os, sys, glob, importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))


def find_m3studio(explicit=None):
    """Return the folder that contains m3studio's io_m3.py, or None.

    Search order: explicit path, environment variable M3STUDIO_DIR, this folder, the Blender add-on and
    extension folders of the current user (Linux, macOS, Windows)."""
    cands = []
    if explicit:
        cands.append(explicit)
    if os.environ.get('M3STUDIO_DIR'):
        cands.append(os.environ['M3STUDIO_DIR'])
    cands.append(HERE)
    home = os.path.expanduser('~')
    roots = [os.path.join(home, '.config', 'blender'),
             os.path.join(home, 'Library', 'Application Support', 'Blender'),
             os.path.join(os.environ.get('APPDATA', ''), 'Blender Foundation', 'Blender')]
    for r in roots:
        for kind in ('scripts/addons', 'extensions/*/'):
            cands += sorted(glob.glob(os.path.join(r, '*', kind, 'm3studio')), reverse=True)
    for c in cands:
        if not c:
            continue
        if os.path.isfile(c) and os.path.basename(c) == 'io_m3.py':
            return os.path.dirname(c)
        if os.path.isfile(os.path.join(c, 'io_m3.py')):
            return c
    return None


def load_io_m3(explicit=None):
    """Import m3studio's io_m3 module from the installed add-on. Exits with a clear message if not found."""
    d = find_m3studio(explicit)
    if not d:
        sys.stderr.write('ERROR: m3studio io_m3.py not found. Install the m3studio add-on (see DEPENDENCIES.md) '
                         'or pass --m3studio <folder containing io_m3.py> or set M3STUDIO_DIR.\n')
        sys.exit(2)
    if 'io_m3' in sys.modules and getattr(sys.modules['io_m3'], '__file__', '').startswith(d):
        return sys.modules['io_m3']
    spec = importlib.util.spec_from_file_location('io_m3', os.path.join(d, 'io_m3.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def text(x, sl=None):
    """Decode an M3 string field (inline chars, bytes, or a reference into the section list)."""
    if sl is not None and hasattr(x, 'entries') and hasattr(x, 'index'):
        try:
            x = sl[x]
        except Exception:
            pass
    x = x.content if hasattr(x, 'content') else x
    if isinstance(x, (bytes, bytearray)):
        return bytes(x).decode('utf-8', 'ignore').rstrip('\x00')
    if isinstance(x, (tuple, list)):
        if x and not isinstance(x[0], str):
            return bytes(bytearray(x)).decode('utf-8', 'ignore').rstrip('\x00')
        return ''.join(x).rstrip('\x00')
    return str(x or '').rstrip('\x00')


def add_m3studio_arg(parser):
    parser.add_argument('--m3studio', metavar='DIR', help='folder with m3studio io_m3.py (default: M3STUDIO_DIR or the installed Blender add-on)')
