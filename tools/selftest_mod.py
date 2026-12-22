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
