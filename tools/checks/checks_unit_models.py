"""Main map and mod check that runs the unit-model animation checks on imported unit and building models."""
import json, os, subprocess, sys, tempfile
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path[:0] = [p for p in (HERE, TOOLS, os.path.join(TOOLS, 'lib'), os.path.join(TOOLS, 'sc2model')) if p not in sys.path]
import m3common as C

RULE = 'GEN-PORTRAIT-01'
CHECKER = os.path.join(TOOLS, 'sc2model', 'portrait_check.py')


def norm(value):
    return (value or '').strip().replace(chr(92), '/').lower()


def unit_models(files):
    """Imported .m3 files used as unit or building models. Portrait-only models use the portrait check."""
    content = {norm(n): (n, b) for n, b in files.items() if norm(n).endswith('.m3')}
    models, elements = {}, []
    for n, b in files.items():
        low = norm(n)
        if low.startswith('base.sc2data/gamedata/') and low.endswith('.xml'):
            try:
                elements.extend(ET.fromstring(b))
            except ET.ParseError:
                continue  # other checks report malformed GameData
    for el in elements:
        if el.tag == 'CModel' and el.get('id'):
            for m in el.findall('Model'):
                if m.get('value'):
                    models.setdefault(el.get('id'), set()).add(norm(m.get('value')))
    units, portraits = set(), set()
    for el in elements:
        if not isinstance(el.tag, str) or not el.tag.startswith('CActor'):
            continue
        for child in el:
            value = child.get('value')
            if not value:
                continue
            assets = models.get(value, set())
            if child.tag == 'PortraitModel' or (child.tag == 'Model' and el.tag == 'CActorPortrait'):
                portraits.update(assets)
            elif el.tag == 'CActorUnit' and child.tag in ('Model', 'PlacementModel'):
                units.update(assets)
    selected = []
    for key in sorted(content):
        name = key.rsplit('/', 1)[-1]
        named_portrait = 'portraits' in key.split('/')[:-1] or 'portrait' in name
        fallback = key.startswith(('assets/units/', 'assets/buildings/'))
        if key in units or (fallback and key not in portraits and not named_portrait):
            selected.append(content[key])
    return selected


def exceptions_for(name, notes):
    """MODE_ASYMMETRY: <asset path> | <left bone>/<right bone> :: <specific reason>"""
    out = []
    for line in (notes or '').splitlines():
        line = line.strip()
        if line.startswith('- '):
            line = line[2:].strip()
        if not line.startswith('MODE_ASYMMETRY:'):
            continue
        value = line.split(':', 1)[1].strip()
        if '|' not in value:
            continue
        model, exception = value.split('|', 1)
        if norm(model) == norm(name):
            exception = exception.strip()
            if exception.endswith('(GEN-MODEL-SYMMETRY-01)'):
                exception = exception[:-len('(GEN-MODEL-SYMMETRY-01)')].strip()
            out.append(exception)
    return tuple(out)


def check_files(files, notes=''):
    selected = unit_models(files)
    if not selected:
        return [('PASS', RULE + ' no imported unit or building models to check')]
    # The M3 file signature can be checked even when m3studio is not installed.
    invalid, readable = [], []
    for name, data in selected:
        raw = data if isinstance(data, bytes) else data.encode('utf-8')
        if raw[:4] in (b'43DM', b'33DM'):
            readable.append((name, data))
        else:
            invalid.append(('FAIL', '%s %s: cannot read model: missing M3 file signature; export the model again' % (RULE, name)))
    if invalid:
        if not readable:
            return invalid
        selected = readable
    studio = C.find_m3studio()
    if not studio:
        return invalid + [('WARN', '%s %s: not checked because m3studio io_m3.py was not found; set M3STUDIO_DIR and rerun, '
                 'or run python3 tools/sc2model/portrait_check.py --unit on this file before delivery' % (RULE, n))
                for n, _ in selected]
    out = list(invalid)
    with tempfile.TemporaryDirectory(prefix='unit_models_') as tmp:
        groups = {}
        names = {}
        for i, (name, data) in enumerate(selected):
            path = os.path.join(tmp, 'model_%d.m3' % i)
            with open(path, 'wb') as f:
                f.write(data if isinstance(data, bytes) else data.encode('utf-8'))
            names[path] = name
            groups.setdefault(exceptions_for(name, notes), []).append(path)
        for exceptions, paths in groups.items():
            cmd = [sys.executable, CHECKER, '--unit', '--json', '--m3studio', studio]
            for e in exceptions:
                cmd.append('--allow-asymmetry=' + e)
            cmd += paths
            try:
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
                data = json.loads(r.stdout)
                if not isinstance(data, list) or [d.get('file') for d in data] != paths:
                    raise ValueError('unexpected checker output')
            except (OSError, subprocess.TimeoutExpired, ValueError, AttributeError) as ex:
                for p in paths:
                    out.append(('FAIL', '%s %s: unit-model check could not run: %s' % (RULE, names[p], ex)))
                continue
            failed = False
            for p, d in zip(paths, data):
                name = names[p]
                if 'error' in d:
                    failed = True
                    out.append(('FAIL', '%s %s: cannot read model: %s' % (RULE, name, d['error'])))
                    continue
                findings = [c for c in d.get('checks', []) if c.get('status') != 'PASS']
                for c in findings:
                    status = c.get('status')
                    msg = '%s %s: %s' % (c.get('rule'), name, c.get('message'))
                    if status == 'INFO':
                        out.append(('PASS', msg))
                    elif status in ('FAIL', 'WARN'):
                        failed = failed or status == 'FAIL'
                        out.append((status, msg))
                    else:
                        failed = True
                        out.append(('FAIL', 'unknown unit-model check status: ' + msg))
                if not any(c.get('status') in ('FAIL', 'WARN') for c in findings):
                    out.append(('PASS', '%s %s: unit-model checks passed (portrait_check.py --unit)' % (RULE, name)))
            if r.returncode and not failed:
                out.append(('FAIL', '%s unit-model check exited with %d: %s' % (RULE, r.returncode, r.stderr[-300:].strip())))
    return out


def notes_for(path, files):
    import checks_command_cards as CCC
    return CCC.notes_for(path, files)


def check_map(c):
    return check_files(c.files, notes_for(c.path, c.files))
