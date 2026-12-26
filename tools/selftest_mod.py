#!/usr/bin/env python3
"""Selftest for tools/checks/check_mod.py.

1. Neutral fixtures (always): the GEN-MOD-26 strict Galaxy check passes a clean library and FAILs a library that
   redeclares a function the Blizzard TriggerLibs stack already declares (the engine then aborts the whole script).
2. Mod mutation selftests (local): every mods/<mod>/selftest_mod.py found on disk builds that mod into a temp folder,
   confirms the clean build passes, then applies one known defect at a time and confirms the matching check FAILs.
   Own mods are not part of the public repository; a public clone runs step 1 only and says so.

  python3 tools/selftest_mod.py        exit 1 on any FAIL"""
import os, sys, glob, subprocess
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools')); sys.path.insert(0, os.path.join(ROOT, 'tools', 'checks')); sys.path.insert(0, os.path.join(ROOT, 'tools', 'lib'))
import check_mod as CM
results = []
def ok(c, m): results.append(bool(c)); print(('PASS ' if c else 'FAIL ') + m)

def main():
    plax = os.environ.get('VSF_PLAXTONY') or os.path.join(ROOT, 'external', 'plaxtony', 'node_modules', 'plaxtony')
    tl, cleanup = CM._merged_triggerlibs()
    try:
        clean = 'void vsf_FixtureHello () {\n    UIDisplayMessage(PlayerGroupAll(), c_messageAreaSubtitle, StringToText("hello"));\n}\n'
        dup = 'native void UIDisplayMessage (playergroup players, int messageType, text message);\n' + clean
        e0 = CM._strict_galaxy_check('fixture_clean.galaxy', clean, plax, tl)
        ok(not e0, 'GEN-MOD-26 neutral clean library has 0 Galaxy errors (%s)' % '; '.join(e0[:2]))
        e1 = CM._strict_galaxy_check('fixture_redeclared.galaxy', dup, plax, tl)
        ok(bool(e1), 'GEN-MOD-26 library that redeclares a stock TriggerLibs function fails (%s)' % '; '.join(e1[:1]))
    finally:
        cleanup()
    # GEN-MOD-18 sounds and unit voice lines: fixtures in tests/fixtures/sound_voice
    fx = os.path.join(ROOT, 'tests', 'fixtures', 'sound_voice')
    stock_dir = os.path.join(fx, 'stock_data')
    stock_ids = CM.load_stock_sound_ids(stock_dir)
    stock_file_ids = CM.load_stock_sound_ids(os.path.join(stock_dir, 'Mods', 'core.sc2mod', 'Base.SC2Data', 'GameData', 'SoundData.xml'))
    ok(stock_ids == stock_file_ids and 'FixtureStockBase' in stock_ids, 'GEN-MOD-18 --stock-data loads the same CSound ids from an extracted folder and from one SoundData.xml')
    expect = {'good': None, 'good_mod_parent': None, 'bad_slot_parent': 'parent "What"',
              'bad_missing_link': 'missing CSound FIX_Unit_Die', 'bad_missing_file': 'Unit_Pissed00.ogg is not in',
              'bad_file_case': 'differs in case'}
    for case, want in expect.items():
        rows = CM.sound_checks(CM.load(os.path.join(fx, case)), 'FIX_')
        fails = [m for st, m in rows if st == 'FAIL']
        if want is None: ok(rows and not fails, 'GEN-MOD-18 fixture %s passes (%s)' % (case, '; '.join(fails)[:200] or 'no FAIL'))
        else: ok(any(want in m for m in fails), 'GEN-MOD-18 fixture %s fails on %s (%s)' % (case, want, '; '.join(fails)[:200] or 'no FAIL'))
    rows = CM.sound_checks(CM.load(os.path.join(fx, 'bad_slot_parent')), 'FIX_')
    txt = ' '.join(m for _, m in rows)
    ok(all(('parent "%s"' % s) in txt for s in ('What', 'Yes', 'Attack')), 'GEN-MOD-18 slot-name parents What, Yes and Attack are all reported')
    rows = CM.sound_checks(CM.load(os.path.join(fx, 'bad_slot_parent')), 'FIX_', stock_data=stock_ids)
    ok(any(st == 'FAIL' and 'parent "What"' in m for st, m in rows), 'GEN-MOD-18 slot-name parents still FAIL with --stock-data')
    # unknown parent: WARN without --stock-data, FAIL with it
    rows = CM.sound_checks(CM.load(os.path.join(fx, 'warn_unknown_parent')), 'FIX_')
    ok(not any(st == 'FAIL' for st, _ in rows) and any(st == 'WARN' and 'FixtureUnknownBase' in m and '--stock-data' in m for st, m in rows),
       'GEN-MOD-18 unknown parent only WARNs without --stock-data and names --stock-data (%s)' % '; '.join('%s %s' % r for r in rows)[:200])
    rows = CM.sound_checks(CM.load(os.path.join(fx, 'warn_unknown_parent')), 'FIX_', stock_data=stock_ids)
    ok(any(st == 'FAIL' and 'FixtureUnknownBase' in m for st, m in rows), 'GEN-MOD-18 unknown parent FAILs with --stock-data (%s)' % '; '.join('%s %s' % r for r in rows)[:200])
    rows = CM.sound_checks(CM.load(os.path.join(fx, 'good_stock_parent')), 'FIX_')
    ok(not any(st == 'FAIL' for st, _ in rows) and any(st == 'WARN' and 'FixtureStockBase' in m for st, m in rows),
       'GEN-MOD-18 stock parent outside the short list WARNs without --stock-data')
    rows = CM.sound_checks(CM.load(os.path.join(fx, 'good_stock_parent')), 'FIX_', stock_data=stock_ids)
    ok(rows and not any(st in ('FAIL', 'WARN') for st, _ in rows), 'GEN-MOD-18 stock parent outside the short list passes with --stock-data (%s)' % '; '.join('%s %s' % r for r in rows)[:200])
    try:
        CM.load_stock_sound_ids(os.path.join(fx, 'does_not_exist')); bad_path = False
    except CM.StockDataError:
        bad_path = True
    ok(bad_path, 'GEN-MOD-18 a missing --stock-data path is an error, not an empty stock list')
    mods = sorted(glob.glob(os.path.join(ROOT, 'mods', '*', 'selftest_mod.py')))
    if not mods: print('SKIP no local mod with a mutation selftest (mods/<mod>/selftest_mod.py)')
    for f in mods:
        r = subprocess.run([sys.executable, f], capture_output=True, text=True)
        bad = [l for l in r.stdout.splitlines() if l.startswith('FAIL')]
        print(r.stdout.splitlines()[-1] if r.stdout.strip() else r.stderr[-300:])
        ok(r.returncode == 0 and not bad, 'mod mutation selftest %s: %s' % (os.path.relpath(f, ROOT), '; '.join(bad)[:300] or 'clean'))
    print('selftest_mod: %d FAIL of %d' % (results.count(False), len(results)))
    sys.exit(0 if all(results) else 1)

if __name__ == '__main__': main()
