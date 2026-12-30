"""Selftest for GEN-MOD-16: ability command indices and transport order targets."""
import inspect, json, os, runpy, subprocess, sys, tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path[:0] = [os.path.join(ROOT, 'tools', 'checks'), os.path.join(ROOT, 'tools', 'lib'), os.path.join(ROOT, 'tools')]

CAT = '<Catalog><CAbilTransport id="VSF_Carrier" parent="OverlordTransport"/></Catalog>'


def script(body, name='VSF_Run'):
    return 'void %s() {' % name + chr(10) + body + chr(10) + '}' + chr(10)


def loop(index):
    return script(chr(10).join([
        'string ab = "OverlordTransport";',
        'if (UnitAbilityExists(ovl, "OverlordSingleTransport")) { ab = "OverlordSingleTransport"; }',
        'unitgroup g = UnitCargoGroup(ovl);',
        'for (i = 1; i <= UnitGroupCount(g, c_unitCountAll); i += 1) {',
        'u = UnitGroupUnit(g, i);',
        'UnitIssueOrder(ovl, OrderTargetingUnit(AbilityCommand(ab, %s), u), c_orderQueueReplace);' % index,
        '}']), 'VSF_UnloadMine')


def files(s):
    return {'Base.SC2Data/GameData/AbilData.xml': CAT.encode(), 'MapScript.galaxy': s.encode()}


def mutations(c, sub, rewrite):
    def broken():
        with open(os.path.join(c, 'MapScript.galaxy'), 'a', encoding='utf-8') as f:
            f.write(chr(10) + script('UnitIssueOrder(u, OrderTargetingPoint(AbilityCommand("OverlordTransport", 99), p), c_orderQueueReplace);',
                                    'VSF_InvalidCommandFixture'))
    return {'transport order uses a nonexistent command index': ('ability_command_indices', broken)}


def run_tests(ok):
    import check_mod as CM
    import checks_ability_commands as C

    def order(kind, idx, ability='"OverlordTransport"'):
        if kind == 'Order':
            return 'UnitIssueOrder(u, Order(AbilityCommand(%s, %s)), c_orderQueueReplace);' % (ability, idx)
        target = 'Point(1.0, 2.0)' if kind == 'OrderTargetingPoint' else 'passenger'
        return 'UnitIssueOrder(u, %s(AbilityCommand(%s, %s), %s), c_orderQueueReplace);' % (kind, ability, idx, target)

    cases = [
        ('unload at point passes', script(order('OrderTargetingPoint', 2), 'VSF_UnloadAtPoint'), None, ''),
        ('official UnloadAt constant passes', script(order('OrderTargetingPoint', 'c_abilTransportCmdUnloadAt')), None, ''),
        ('LoadAll at a point fails', script(order('OrderTargetingPoint', 4)), 'FAIL', 'LoadAll'),
        ('UnloadUnit at a point fails', script(order('OrderTargetingPoint', 3)), 'FAIL', 'UnloadUnit'),
        ('Load at a point fails', script(order('OrderTargetingPoint', 0)), 'FAIL', 'Load'),
        ('UnloadAll at a point fails', script(order('OrderTargetingPoint', 1)), 'FAIL', 'UnloadAll'),
        ('UnloadAt targeting a unit fails', script(order('OrderTargetingUnit', 2)), 'FAIL', 'does not target a unit'),
        ('UnloadAt without a target fails', script(order('Order', 2)), 'FAIL', 'needs a destination point'),
        ('legitimate loading passes', script(order('OrderTargetingUnit', 0)), None, ''),
        ('legitimate LoadAll passes', script(order('OrderTargetingUnit', 4), 'VSF_LoadNearby'), None, ''),
        ('legitimate single passenger unload passes', script(order('OrderTargetingUnit', 3), 'VSF_UnloadOne'), None, ''),
        ('legitimate unload all passes', script(order('Order', 1), 'VSF_UnloadAll'), None, ''),
        ('unload comment with LoadAll fails', script('// Unload at the selected point' + chr(10) + 'abilcmd cmd = AbilityCommand("OverlordTransport", 4);'), 'FAIL', 'UnloadAt (2)'),
        ('unload comment with UnloadUnit fails', script('// Unload at the selected point' + chr(10) + order('OrderTargetingUnit', 3)), 'FAIL', 'UnloadAt (2)'),
        ('index outside transport commands fails', script(order('OrderTargetingPoint', 5)), 'FAIL', 'no command with this index'),
        ('negative index fails', script(order('Order', -1)), 'FAIL', 'no command with this index'),
        ('constant of another ability class fails', script(order('Order', 'c_abilMoveCmdMove')), 'FAIL', 'command constant of CAbilMove'),
        ('cloned transport is checked', script(order('OrderTargetingPoint', 4, '"VSF_Carrier"')), 'FAIL', 'VSF_Carrier'),
        ('stored point order is checked', script('abilcmd cmd = AbilityCommand("OverlordTransport", 4);' + chr(10) + 'UnitIssueOrder(u, OrderTargetingPoint(cmd, Point(1.0, 2.0)), c_orderQueueReplace);'), 'FAIL', 'LoadAll'),
        ('index variable is resolved', script('int idx = 3;' + chr(10) + order('OrderTargetingPoint', 'idx')), 'FAIL', 'UnloadUnit'),
        ('commented-out wrong order passes', script('// ' + order('OrderTargetingPoint', 4) + chr(10) + '/* ' + order('OrderTargetingPoint', 3) + ' */'), None, ''),
        ('string containing a wrong order passes', script('TextTag text; Debug("AbilityCommand(...)");'), None, ''),
        ('non-transport point order passes', script(order('OrderTargetingPoint', 0, '"move"')), None, ''),
        ('dynamic command is left to review', script(order('OrderTargetingUnit', 'dynamicIndex', 'dynamicAbility')), None, ''),
    ]
    for name, s, level, needle, in cases:
        rows = C.check_files(files(s))
        bad = [r for r in rows if r[0] in ('FAIL', 'WARN')]
        if level is None:
            good = not bad and any(r[0] == 'PASS' for r in rows)
        else:
            good = len(bad) == 1 and bad[0][0] == level and needle in bad[0][1]
        ok(good, 'GEN-MOD-16 ' + name + ('' if good else ': ' + repr(rows)))

    for index, level, label in ((4, 'FAIL', 'LoadAll'), (3, 'WARN', 'UnloadUnit')):
        rows = C.check_files(files(loop(index)))
        bad = [r for r in rows if r[0] in ('FAIL', 'WARN')]
        ok(len(bad) == 2 and all(s == level and label in m and 'UnloadAt (2)' in m for s, m in bad),
           'GEN-MOD-16 unload loop through ability variables with %s reports %s for both transports' % (label, level) + ': ' + repr(len(bad)))

    bad = C.check_files({'Base.SC2Data/GameData/AbilData.xml': b'<Catalog><broken></Catalog>'})
    ok(sum(s == 'FAIL' and 'does not parse' in m for s, m in bad) == 1, 'GEN-MOD-16 malformed XML fails')

    official = C.A.data()['commands']['CAbilTransport']
    ok(official == {'0': 'Load', '1': 'UnloadAll', '2': 'UnloadAt', '3': 'UnloadUnit', '4': 'LoadAll'},
       'GEN-MOD-16 transport command indices match the official constants')

    with tempfile.TemporaryDirectory(prefix='ability_cmd_selftest_') as tmp:
        good = os.path.join(tmp, 'Fixture.SC2Map')
        runpy.run_path(os.path.join(ROOT, 'tests', 'fixtures', 'good_mission.py'))['make']().build(good)
        comp = os.path.join(tmp, 'Fixture_components')
        from sc2forge import reader, mpq
        base = reader.read_folder(comp)
        key = next(k for k in base if k.replace(chr(92), '/') == 'MapScript.galaxy')
        original = base[key]
        for label, idx, count in (('valid', 2, 0), ('wrong', 4, 1)):
            with open(os.path.join(comp, 'MapScript.galaxy'), 'wb') as f:
                f.write(original + chr(10).encode() + script(order('OrderTargetingPoint', idx), 'VSF_UnloadTransport').encode())
            archive = os.path.join(tmp, label + '.SC2Map')
            mpq.write(archive, reader.read_folder(comp))
            out = os.path.join(tmp, label + '.json')
            subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'checks', 'run_all.py'), archive, '--map-only', '--json', out],
                           capture_output=True, text=True)
            with open(out, encoding='utf-8') as f:
                report = json.load(f)
            found = [r for r in report if r['check'] == 'ability_command_indices' and r['status'] == 'FAIL']
            present = [r for r in report if r['check'] == 'ability_command_indices']
            ok(len(found) == count and bool(present), 'GEN-MOD-16 run_all.py on a generated %s archive reports %d failure(s)' % (label, count))
    ok('out += CAC.check_files(files)' in inspect.getsource(CM.run), 'GEN-MOD-16 is called by check_mod.py')


if __name__ == '__main__':
    results = []

    def show(c, m):
        results.append(bool(c))
        print(('PASS ' if c else 'FAIL ') + m)

    run_tests(show)
    print('%d/%d passed' % (sum(results), len(results)))
    sys.exit(0 if all(results) else 1)
