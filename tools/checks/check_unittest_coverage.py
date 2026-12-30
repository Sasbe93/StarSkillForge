#!/usr/bin/env python3
"""GEN-TEST-03: every mod-added unit, ability, upgrade, behaviour and weapon must be referenced by the unit test map.

  python3 tools/checks/check_unittest_coverage.py <mod.SC2Mod> --test <UnitTest.SC2Map> [--allowlist allowlist.json]

<mod> is an archive, a component folder, a GameData folder or a single catalog XML file (a map with its own custom
data is also accepted). --test is repeatable and accepts a test map (archive or folder), a dedicated .galaxy script
or a JSON file. Allowlist: a JSON object {"<id>": "<reason>"} or {"UnitData:<id>": "<reason>"}; reasons must be
specific and wildcards are not accepted.

Build scripts call require_coverage(mod, tests, allowlist=None), which raises SystemExit on failure.
Exit codes: 0 every id is covered or allowlisted, 1 coverage failure, 2 unreadable or invalid input.
Static coverage only: a reference does not prove that the test asserts the right behaviour in game.
"""
import argparse, json, os, re, sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path[:0] = [HERE, os.path.join(ROOT, 'tools', 'lib')]

CATALOGS = {
    'UnitData': 'CUnit',
    'AbilData': 'CAbil',
    'UpgradeData': 'CUpgrade',
    'BehaviorData': 'CBehavior',
    'WeaponData': 'CWeapon',
}
TOKEN = re.compile(r'[A-Za-z_][A-Za-z0-9_]*')
LEX = re.compile(r'"(?:\\.|[^"\\])*"' + r"|'(?:\\.|[^'\\])*'|//[^\n]*|/\*.*?\*/|[A-Za-z_]\w*|\d+|\s+|.", re.S)
PLACEHOLDERS = {'todo', 'tbd', 'none', 'n/a', 'na', 'unknown', 'fixme', 'reason', '-'}


class InputError(Exception):
    pass


def decode(b):
    if isinstance(b, str):
        return b.lstrip('\ufeff')
    return b.decode('utf-8-sig', 'replace')


def norm(files):
    return {k.replace('\\', '/'): v for k, v in files.items()}


def load(path):
    if isinstance(path, dict):
        return norm(path)
    if not os.path.exists(path):
        raise InputError('path does not exist: %s' % path)
    if os.path.isfile(path):
        base = os.path.basename(path)
        if base.lower().endswith(('.galaxy', '.json', '.xml')):
            with open(path, 'rb') as f:
                data = f.read()
            if base.lower().endswith('.xml'):
                return {'Base.SC2Data/GameData/' + base: data}
            return {base: data}
    from sc2forge import reader
    try:
        files = reader.read_folder(path) if os.path.isdir(path) else reader.read_archive(path)
    except Exception as e:
        raise InputError('cannot read %s: %s' % (path, e))
    return norm(files)


def stock_ids():
    with open(os.path.join(ROOT, 'tools', 'lib', 'sc2forge', 'data', 'sc2_ids.json'), encoding='utf8') as f:
        ids = json.load(f)
    with open(os.path.join(ROOT, 'tools', 'lib', 'sc2forge', 'data', 'sc2_catalog_refs.json'), encoding='utf8') as f:
        refs = json.load(f)
    with open(os.path.join(HERE, 'data', 'stock_unit_display.json'), encoding='utf8') as f:
        display = json.load(f)
    return {
        'UnitData': set(ids['units']),
        'AbilData': set(ids['abilities']) | set(refs['abilities']),
        'UpgradeData': set(ids['upgrades']) | {'ZergGroundArmors', 'ZergFlyerArmors', 'ZergFlyerWeapons', 'ZergMeleeWeapons', 'ZergMissileWeapons'},
        'BehaviorData': set(refs['behaviors']) | set(display.get('hidden_behaviors', [])),
        'WeaponData': set(refs['weapons']),
    }


def manifest(files):
    for d in ('StarSkillForge/', 'VibeStarForge/'):
        if d + 'manifest.json' in files:
            try:
                return json.loads(decode(files[d + 'manifest.json']))
            except ValueError as e:
                raise InputError('invalid manifest: %s' % e)
    return {}


def modified_ids(files, prefix=None, stock=None):
    """Return {catalog: set(ids)} for every entry the mod or map adds. Only known stock overrides are excluded."""
    files = norm(files)
    stock = stock_ids() if stock is None else stock
    prefix = prefix or manifest(files).get('prefix')
    out = {c: set() for c in CATALOGS}
    found = 0
    for name in sorted(files):
        low = name.lower()
        if not low.endswith('.xml'):
            continue
        base = low.rsplit('/', 1)[-1][:-4]
        catalogs = {c.lower(): c for c in CATALOGS}
        named = catalogs.get(base)
        in_data = '/gamedata/' in '/' + low
        if not in_data and not (named and '/' not in name):
            continue
        try:
            root = ET.fromstring(files[name])
        except ET.ParseError as e:
            raise InputError('%s does not parse: %s' % (name, e))
        found += 1
        for el in root:
            if not isinstance(el.tag, str):
                continue
            i = el.get('id')
            if not i:
                continue
            for c, cls in CATALOGS.items():
                if el.tag.startswith(cls):
                    if (prefix and i.startswith(prefix)) or i not in stock.get(c, set()):
                        out[c].add(i)
                    break
    if not found:
        raise InputError('no GameData catalog XML found in the mod or map')
    return out


def tokens(text):
    return [t for t in LEX.findall(decode(text)) if not t.isspace() and not t.startswith('//') and not t.startswith('/*')]


def split_galaxy(text):
    """Top-level chunks: (function name or None, list of tokens)."""
    ts = tokens(text)
    out, cur, depth = [], [], 0
    for t in ts:
        cur.append(t)
        if t == '{':
            depth += 1
        elif t == '}':
            depth -= 1
            if depth <= 0:
                depth = 0
                head = cur[:cur.index('{')]
                name = None
                if '(' in head:
                    p = head.index('(')
                    if p and (head[0] != 'struct'):
                        name = head[p - 1]
                out.append((name, cur))
                cur = []
        elif depth == 0 and (t == ';' ):
            out.append((None, cur))
            cur = []
    if cur:
        out.append((None, cur))
    return out


def json_refs(data):
    out = set()
    if isinstance(data, str):
        out.update(TOKEN.findall(data))
    elif isinstance(data, list):
        for x in data:
            out.update(json_refs(x))
    elif isinstance(data, dict):
        for k, v in data.items():
            out.update(json_refs(k))
            out.update(json_refs(v))
    return out


def string_refs(ts, out):
    for t in ts:
        if t.startswith('"'):
            # Escaped characters separate an id from neighbouring text, for example a newline.
            s = re.sub(r'\\[nrt]', ' ', t[1:-1])
            out.update(TOKEN.findall(s))


def test_refs(mod_files, tests, same_source=False):
    """References in the test scripts. Catalog data, comments and code copied from the mod itself do not count."""
    mod_funcs, mod_chunks = set(), set()
    if not same_source:
        for n, b in norm(mod_files).items():
            if n.lower().endswith('.galaxy'):
                for name, ts in split_galaxy(b):
                    key = tuple(ts)
                    if name:
                        mod_funcs.add(key)
                    else:
                        mod_chunks.add(key)
    refs = set()
    scripts = 0
    for test in tests:
        for n, b in sorted(norm(test).items()):
            low = n.lower()
            if low.endswith('.galaxy'):
                scripts += 1
                for name, ts in split_galaxy(b):
                    key = tuple(ts)
                    if (name and key in mod_funcs) or (not name and key in mod_chunks):
                        continue
                    string_refs(ts, refs)
            elif low.endswith('.json') and '/' not in n:
                scripts += 1
                try:
                    refs.update(json_refs(json.loads(decode(b))))
                except ValueError as e:
                    raise InputError('%s is not valid JSON: %s' % (n, e))
    if not scripts:
        raise InputError('no test script found: pass the unit test map or its dedicated .galaxy or .json test file')
    return refs


def read_allowlist(value):
    if value is None:
        return {}
    if isinstance(value, dict):
        data = value
    else:
        def pairs(items):
            d = {}
            for k, v in items:
                if k in d:
                    raise InputError('duplicate allowlist entry: %s' % k)
                d[k] = v
            return d
        try:
            with open(value, encoding='utf-8-sig') as f:
                data = json.load(f, object_pairs_hook=pairs)
        except (OSError, ValueError) as e:
            raise InputError('cannot read allowlist %s: %s' % (value, e))
    if not isinstance(data, dict):
        raise InputError('allowlist must be a JSON object mapping each id to a reason')
    return data


def check_coverage(mod, tests, allowlist=None, prefix=None, stock=None):
    """Return a report dict. mod and each test are paths or {relative name: bytes} dictionaries."""
    mf = load(mod)
    if isinstance(tests, (str, dict)):
        tests = [tests]
    if not tests:
        raise InputError('no unit test given')
    loaded = [load(t) for t in tests]
    same = len(tests) == 1 and (
        (isinstance(mod, str) and isinstance(tests[0], str) and os.path.abspath(mod) == os.path.abspath(tests[0])))
    # A dedicated script can never be the mod itself unless both refer to the same object.
    ids = modified_ids(mf, prefix=prefix, stock=stock)
    refs = test_refs(mf, loaded, same_source=same)
    allowed = read_allowlist(allowlist)
    errors, used = [], set()
    counts, covered, exempt, missing = {}, [], [], []
    for c in CATALOGS:
        counts[c] = len(ids[c])
        for i in sorted(ids[c]):
            key = '%s:%s' % (c, i)
            a = key if key in allowed else (i if i in allowed else None)
            if i in refs:
                covered.append(key)
                if a:
                    used.add(a)
            elif a:
                used.add(a)
                reason = allowed[a]
                if not isinstance(reason, str) or reason.strip().lower() in PLACEHOLDERS or len(re.findall(r'[A-Za-z]', reason)) < 3:
                    errors.append('allowlist entry %s has no specific reason' % a)
                else:
                    exempt.append((key, reason.strip()))
            else:
                missing.append(key)
    for a in sorted(set(allowed) - used):
        errors.append('allowlist entry %s names no mod-added id (wildcards are not supported)' % a)
    return dict(ok=not missing and not errors, counts=counts, covered=covered, allowlisted=exempt,
                missing=missing, errors=errors)


def report_lines(r):
    lines = []
    for k, why in r['allowlisted']:
        lines.append(('PASS', 'GEN-TEST-03 allowlisted %s :: %s' % (k, why)))
    for k in r['missing']:
        lines.append(('FAIL', 'GEN-TEST-03 %s is not referenced by the unit test map' % k))
    for e in r['errors']:
        lines.append(('FAIL', 'GEN-TEST-03 ' + e))
    total = sum(r['counts'].values())
    lines.append(('PASS' if r['ok'] else 'FAIL',
                  'GEN-TEST-03 unit test coverage: %d mod-added ids, %d referenced, %d allowlisted, %d missing '
                  '(static; the in-game run proves the behaviour)' % (total, len(r['covered']), len(r['allowlisted']), len(r['missing']))))
    return lines


def require_coverage(mod, tests, allowlist=None, prefix=None):
    """Call from a build script before delivering; stops the build when coverage is incomplete."""
    try:
        r = check_coverage(mod, tests, allowlist=allowlist, prefix=prefix)
    except InputError as e:
        raise SystemExit('FAIL GEN-TEST-03 ' + str(e))
    for st, msg in report_lines(r):
        print(st, msg)
    if not r['ok']:
        raise SystemExit(1)
    return r


def rows_for(mod, tests, allowlist=None, prefix=None):
    try:
        return report_lines(check_coverage(mod, tests, allowlist=allowlist, prefix=prefix))
    except InputError as e:
        return [('FAIL', 'GEN-TEST-03 ' + str(e))]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0], epilog=__doc__.split('\n', 1)[1],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('mod', help='built mod or map containing the custom data')
    ap.add_argument('--test', action='append', required=True, help='unit test map or dedicated test script; repeatable')
    ap.add_argument('--allowlist', help='JSON object mapping untested ids to reasons')
    ap.add_argument('--prefix', help='mod id prefix; ids with this prefix always count as mod-added')
    ap.add_argument('--json', action='store_true', help='print the report as JSON')
    a = ap.parse_args(argv)
    try:
        r = check_coverage(a.mod, a.test, allowlist=a.allowlist, prefix=a.prefix)
    except InputError as e:
        print('FAIL GEN-TEST-03 ' + str(e), file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps(r, indent=2))
    else:
        for st, msg in report_lines(r):
            print(st, msg)
    return 0 if r['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
