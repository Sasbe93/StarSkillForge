"""Selftest for GEN-CLONE-01: inherited requirements of cloned abilities."""
import inspect, os, runpy, subprocess, sys, tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path[:0] = [os.path.join(ROOT, 'tools', 'checks'), os.path.join(ROOT, 'tools', 'lib'), os.path.join(ROOT, 'tools')]

CLONE = '<CAbilEffectInstant id="VSF_Spawn" parent="SwarmHostSpawnLocusts"/>'
UNIT = '<CUnit id="VSF_Caster" parent="Zergling"><AbilArray Link="VSF_Spawn"/></CUnit>'


def files(x):
    key = 'Base.SC2Data/GameData/AbilData.xml'.replace('/', chr(92))
    return {key: ('<?xml version="1.0" encoding="utf-8"?>' + chr(10) + '<Catalog>' + x + '</Catalog>').encode('utf-8-sig')}


def mutations(c, sub, rewrite):
    def broken():
        p = os.path.join(c, 'Base.SC2Data', 'GameData', 'AbilityRequirementFixture.xml')
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'wb') as f:
            f.write(next(iter(files(CLONE).values())))
    return {'WARN: cloned ability keeps a caster condition': ('inherited_ability_requirements', broken)}


def run_tests(ok):
    import checks as K
    import check_mod as CM
    import checks_ability_requirements as C

    cleared = '<CAbilEffectInstant id="VSF_Spawn" parent="SwarmHostSpawnLocusts"><CmdButtonArray index="Execute" Requirements=""/></CAbilEffectInstant>'
    cases = [
        ('inherited caster condition warns', CLONE + UNIT, '', 'WARN', 'TrainInfestedTerran', 1),
        ('clone without a listed user warns', CLONE, '', 'WARN', 'inherits SwarmHostSpawn', 1),
        ('second-generation clone warns', CLONE.replace('VSF_Spawn', 'VSF_Middle') + '<CAbilEffectInstant id="VSF_Spawn" parent="VSF_Middle"/>' + UNIT, '', 'WARN', 'TrainInfestedTerran', 2),
        ('cleared requirement passes', cleared + UNIT, '', 'PASS', '', 0),
        ('replacement requirement passes', cleared.replace('Requirements=""', 'Requirements="VSF_Own"') + UNIT, '', 'PASS', '', 0),
        ('clearing another command does not clear this one', CLONE.replace('/>', '><CmdButtonArray index="Cancel" Requirements=""/></CAbilEffectInstant>') + UNIT, '', 'WARN', 'TrainInfestedTerran', 1),
        ('caster that has the required behaviour passes', CLONE + '<CUnit id="VSF_Caster"><AbilArray Link="VSF_Spawn"/><BehaviorArray Link="TrainInfestedTerran"/></CUnit>', '', 'PASS', '', 0),
        ('ability without parent passes', '<CAbilEffectInstant id="VSF_Spawn"/>' + UNIT, '', 'PASS', '', 0),
        ('documented intended condition passes', CLONE + UNIT, 'INHERITED_REQUIREMENT_OK: VSF_Spawn/SwarmHostSpawn :: the caster receives this behaviour from a script', 'PASS', 'intentionally kept', 0),
        ('note for another ability does not silence warning', CLONE + UNIT, 'INHERITED_REQUIREMENT_OK: VSF_Other/SwarmHostSpawn :: the caster receives this behaviour from a script', 'WARN', 'TrainInfestedTerran', 1),
        ('note without a specific reason does not silence warning', CLONE + UNIT, 'INHERITED_REQUIREMENT_OK: VSF_Spawn/SwarmHostSpawn :: ok', 'WARN', 'TrainInfestedTerran', 1),
        ('commented-out clone passes', '<!-- ' + CLONE + ' -->', '', 'PASS', '', 0),
    ]
    for name, x, note, status, needle, count in cases:
        rows = C.check_files(files(x), note)
        warns = [m for s, m in rows if s == 'WARN']
        good = len(warns) == count and not any(s == 'FAIL' for s, _ in rows) and any(s == status and needle in m for s, m in rows)
        ok(good, 'GEN-CLONE-01 ' + name + ('' if good else ': ' + repr(rows)))

    bad = C.check_files({'Base.SC2Data/GameData/AbilData.xml': b'<Catalog><broken></Catalog>'})
    ok(sum(s == 'FAIL' and 'does not parse' in m for s, m in bad) == 1, 'GEN-CLONE-01 malformed XML fails')

    with tempfile.TemporaryDirectory(prefix='ability_req_selftest_') as tmp:
        good = os.path.join(tmp, 'Fixture.SC2Map')
        runpy.run_path(os.path.join(ROOT, 'tests', 'fixtures', 'good_mission.py'))['make']().build(good)
        comp = os.path.join(tmp, 'Fixture_components')
        p = os.path.join(comp, 'Base.SC2Data', 'GameData', 'AbilityRequirementFixture.xml')
        os.makedirs(os.path.dirname(p), exist_ok=True)
        from sc2forge import reader, mpq
        import json
        for label, x, count in (('cleared', cleared, 0), ('inherited', CLONE, 1)):
            with open(p, 'wb') as f:
                f.write(next(iter(files(x + UNIT).values())))
            archive = os.path.join(tmp, label + '.SC2Map')
            mpq.write(archive, reader.read_folder(comp))
            out = os.path.join(tmp, label + '.json')
            subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'checks', 'run_all.py'), archive, '--map-only', '--json', out],
                           capture_output=True, text=True)
            with open(out, encoding='utf-8') as f:
                report = json.load(f)
            found = [r for r in report if r['check'] == 'inherited_ability_requirements' and r['status'] == 'WARN']
            ok(len(found) == count and all('VSF_Spawn' in r['msg'] for r in found),
               'GEN-CLONE-01 run_all.py on a generated %s archive reports %d warning(s)' % (label, count))
        with open(p, 'wb') as f:
            f.write(next(iter(files(CLONE + UNIT).values())))
        with open(os.path.join(tmp, 'Unrelated.md'), 'w', encoding='utf-8') as f:
            f.write('INHERITED_REQUIREMENT_OK: VSF_Spawn/SwarmHostSpawn :: the caster receives this behaviour from a script')
        rows = C.check_map(K.Ctx(comp))
        ok(sum(s == 'WARN' for s, _ in rows) == 1, 'GEN-CLONE-01 an unrelated file does not silence the warning')
    ok('out += CAR.mod_findings(files, path)' in inspect.getsource(CM.run), 'GEN-CLONE-01 is called by check_mod.py')


if __name__ == '__main__':
    results = []

    def show(c, m):
        results.append(bool(c))
        print(('PASS ' if c else 'FAIL ') + m)

    run_tests(show)
    print('%d/%d passed' % (sum(results), len(results)))
    sys.exit(0 if all(results) else 1)
