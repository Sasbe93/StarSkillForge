"""Selftest for GEN-TEST-03: the unit test map covers every mod-added id, or the build fails."""
import contextlib, io, json, os, subprocess, sys, tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path[:0] = [os.path.join(ROOT, 'tools', 'checks'), os.path.join(ROOT, 'tools', 'lib')]
import check_unittest_coverage as C

ENTRIES = {
    'UnitData': ('CUnit', 'FX_Unit'),
    'AbilData': ('CAbilMorph', 'FX_Morph'),
    'UpgradeData': ('CUpgrade', 'FX_Upgrade'),
    'BehaviorData': ('CBehaviorBuff', 'FX_Buff'),
    'WeaponData': ('CWeaponLegacy', 'FX_Weapon'),
}
IDS = [v[1] for v in ENTRIES.values()]


def mod(extra=None):
    files = {}
    for cat, (tag, i) in ENTRIES.items():
        files['Base.SC2Data\\GameData\\%s.xml' % cat] = ('<Catalog><%s id="%s"/></Catalog>' % (tag, i)).encode()
    files['Base.SC2Data\\TriggerLibs\\Library.galaxy'] = b'void LibInit () {\n  UnitCreate("FX_Unit");\n}\n'
    if extra:
        files.update(extra)
    return files


def script(ids):
    body = ''.join('    Test("%s");\n' % i for i in ids)
    return {'MapScript.galaxy': ('void RunTests () {\n' + body + '}\n').encode()}


def run_tests(ok):
    full = C.check_coverage(mod(), script(IDS))
    ok(full['ok'] and len(full['covered']) == 5, 'GEN-TEST-03 complete unit test covers all five catalogs')
    for n, cat in enumerate(ENTRIES):
        r = C.check_coverage(mod(), script(IDS[:n] + IDS[n + 1:]))
        ok(not r['ok'] and r['missing'] == ['%s:%s' % (cat, IDS[n])], 'GEN-TEST-03 missing %s id fails' % cat)

    t = {'MapScript.galaxy': (script(IDS[1:])['MapScript.galaxy'].decode()
         + '// "FX_Unit"\n/* "FX_Unit" */\nvoid Other () { Test("FX_Unit2"); Test("Other_FX_Unit"); }\n').encode(),
         'Base.SC2Data/GameData/UnitData.xml': b'<Catalog><CUnit id="FX_Unit"/></Catalog>'}
    r = C.check_coverage(mod(), t)
    ok(r['missing'] == ['UnitData:FX_Unit'], 'GEN-TEST-03 comments, longer ids and embedded catalog data are not coverage')

    copied = {'MapScript.galaxy': b'void LibInit () { UnitCreate("FX_Unit"); }\n' + script(IDS[1:])['MapScript.galaxy']}
    r = C.check_coverage(mod(), copied)
    ok(r['missing'] == ['UnitData:FX_Unit'], 'GEN-TEST-03 code copied from the mod into the test map is not coverage')

    r = C.check_coverage(mod(), script(IDS[1:]))
    partial = script(IDS[1:])
    r = C.check_coverage(mod(), partial, allowlist={'FX_Unit': 'Invisible helper used only by the editor preview'})
    ok(r['ok'] and len(r['allowlisted']) == 1, 'GEN-TEST-03 allowlist entry with a reason exempts the id')
    r = C.check_coverage(mod(), partial, allowlist={'UnitData:FX_Unit': 'Invisible helper used only by the editor preview'})
    ok(r['ok'], 'GEN-TEST-03 catalog-specific allowlist entry works')
    for bad in ('', '   ', 'TODO', None, True, []):
        r = C.check_coverage(mod(), partial, allowlist={'FX_Unit': bad})
        ok(not r['ok'], 'GEN-TEST-03 allowlist entry without a real reason fails (%r)' % (bad,))
    for bad in ('FX_*', 'FX_Typo'):
        r = C.check_coverage(mod(), partial, allowlist={'FX_Unit': 'Invisible helper for the editor preview', bad: 'Some other documented reason'})
        ok(not r['ok'], 'GEN-TEST-03 wildcard or unknown allowlist entry fails (%s)' % bad)

    stock = {c: set() for c in C.CATALOGS}
    stock['UnitData'] = {'Marine'}
    m = mod({'Base.SC2Data/GameData/UnitData.xml': b'<Catalog><CUnit id="FX_Unit"/><CUnit id="Marine"/><CUnit id="NoPrefix"/></Catalog>'})
    r = C.check_coverage(m, script(IDS), stock=stock, prefix='FX_')
    ok(r['missing'] == ['UnitData:NoPrefix'], 'GEN-TEST-03 stock overrides are excluded and unprefixed new ids are required')

    r = C.check_coverage(mod(), script([x + ',Execute' for x in IDS]))
    ok(r['ok'], 'GEN-TEST-03 ability command references cover the ability id')
    r = C.check_coverage(mod(), {'tests.json': json.dumps({'tests': IDS}).encode()})
    ok(r['ok'], 'GEN-TEST-03 JSON test file is supported')

    for name, m, t in (
        ('malformed catalog', mod({'Base.SC2Data/GameData/UnitData.xml': b'<Catalog'}), script(IDS)),
        ('no catalog', {}, script(IDS)),
        ('no test script', mod(), {'Base.SC2Data/GameData/UnitData.xml': b'<Catalog/>'}),
    ):
        rows = C.rows_for(m, t)
        ok(any(s == 'FAIL' for s, _ in rows), 'GEN-TEST-03 %s fails' % name)

    with contextlib.redirect_stdout(io.StringIO()):
        try:
            C.require_coverage(mod(), partial)
            stopped = False
        except SystemExit as e:
            stopped = bool(e.code)
        good = C.require_coverage(mod(), script(IDS))
    ok(stopped and good['ok'], 'GEN-TEST-03 build gate stops an incomplete build and lets a complete build continue')

    with tempfile.TemporaryDirectory() as tmp:
        mp = os.path.join(tmp, 'mod')
        for n, b in mod().items():
            p = os.path.join(mp, *n.split('\\'))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, 'wb') as f:
                f.write(b)
        tp = os.path.join(tmp, 'tests.galaxy')
        cmd = [sys.executable, os.path.join(ROOT, 'tools', 'checks', 'check_unittest_coverage.py'), mp, '--test', tp]
        codes = []
        for ids in (IDS, IDS[:-1]):
            with open(tp, 'wb') as f:
                f.write(script(ids)['MapScript.galaxy'])
            codes.append(subprocess.run(cmd, capture_output=True).returncode)
        os.remove(tp)
        codes.append(subprocess.run(cmd, capture_output=True).returncode)
        ok(codes == [0, 1, 2], 'GEN-TEST-03 command line exit codes: complete 0, missing 1, unreadable 2 (%r)' % (codes,))


if __name__ == '__main__':
    rows = []
    def ok(c, m):
        rows.append(bool(c))
        print(('PASS ' if c else 'FAIL ') + m)
    run_tests(ok)
    sys.exit(0 if all(rows) else 1)
