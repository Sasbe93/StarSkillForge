#!/usr/bin/env python3
"""Selftest: campaign black-mask fog (MIS-FOG-01) known-bad/known-good."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'checks')); sys.path.insert(0, os.path.join(HERE, 'lib'))
import checks_fog as R
from sc2forge import mapinfo

def files(fog):
    m = mapinfo.new(64, 64, [8, 8, 56, 56], 'Aiur', [{'id': 1, 'control': 'user'}], fog=fog)
    return {'MapInfo': mapinfo.write(m)}
GOOD = ('void vsf_MissionInit () {\n'
        '    CinematicFade(false, 0.0, c_fadeStyleNormal, ColorWithAlpha(0.0,0.0,0.0,0.0), 0.0, true);\n'
        '    vsf_DifficultyDialog();\n}\n'
        'void vsf_MainSpoilerApply () {\n    VisRevealArea(1, RegionEntireMap(), 0.0, false);\n}\n')
def fails(f, s):
    return [m for st, m in R.fog_findings(f, s) if st == 'FAIL']
def run_tests(ok):
    cases = [
        ('black fog + black opening good', not fails(files('Black'), GOOD)),
        ('black-no-unhide fog good', not fails(files('BlackNoUnhide'), GOOD)),
        ('dark fog bad (playtest regression)', any('not black mask' in m for m in fails(files('Dark'), GOOD))),
        ('grey fog bad', any('not black mask' in m for m in fails(files('Grey'), GOOD))),
        ('missing MapInfo bad', bool(fails({}, GOOD))),
        ('no black opening cover bad', any('open all black' in m for m in fails(files('Black'), 'void vsf_MissionInit () {\n    vsf_DifficultyDialog();\n}\n'))),
        ('whole-map reveal bad', any('entire map' in m for m in fails(files('Black'), GOOD + 'void x () { VisRevealArea(1, RegionEntireMap(), 0.0, false); }\n'))),
        ('mask disable bad', any('disables mask/fog' in m for m in fails(files('Black'), GOOD + 'void x () { VisEnable(c_visTypeMask, false); }\n'))),
    ]
    cases += [
        ('duration 22-28 good', not [m for st, m in R.duration_findings('ESTIMATED_DURATION: 22-28 min :: route') if st == 'FAIL']),
        ('duration missing bad', bool([m for st, m in R.duration_findings('') if st == 'FAIL'])),
        ('duration short bad', bool([m for st, m in R.duration_findings('ESTIMATED_DURATION: 8-10 min :: walk') if st == 'FAIL'])),
        ('duration exception good', not [m for st, m in R.duration_findings('ESTIMATED_DURATION: 8-10 min :: walk\nDURATION_EXCEPTION: tutorial prologue mission by design') if st == 'FAIL']),
        ('tech unresearched blink bad', bool([m for st, m in R.tech_availability_findings('<Objects><Unit Player="1" UnitType="Stalker"/></Objects>', '', '') if st == 'FAIL'])),
        ('tech granted blink good', not [m for st, m in R.tech_availability_findings('<Objects><Unit Player="1" UnitType="Stalker"/></Objects>', 'TechTreeUpgradeAddLevel(1, "BlinkTech", 1);', '') if st == 'FAIL']),
    ]
    for name, cond in cases:
        ok(cond, 'fog: %s' % name)
    return all(c for _, c in cases)
def main():
    results = []
    run_tests(lambda cond, msg: results.append((cond, msg)) or print(('PASS ' if cond else 'FAIL ') + msg))
    bad = [m for c, m in results if not c]
    print('selftest_fog: %d FAIL of %d' % (len(bad), len(results)))
    return 1 if bad else 0
if __name__ == '__main__':
    sys.exit(main())
