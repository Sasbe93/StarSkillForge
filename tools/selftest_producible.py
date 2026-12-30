#!/usr/bin/env python3
"""Selftest for GEN-PROD-01: custom units are produced through real command-card buttons."""
import inspect, json, os, sys, tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path[:0] = [os.path.join(ROOT, 'tools', 'checks'), os.path.join(ROOT, 'tools', 'lib')]
import checks_producible as C


def fixture(button=True, has_abil=True, extra_units='', extra_abil='', extra_effects='', script='', players=None, note='',
            remove_old=False):
    buttons = ''
    if remove_old:
        buttons += '<LayoutButtons index="5" removed="1"/>'
    if button:
        buttons += '<LayoutButtons Face="VSF_Custom" Type="AbilCmd" AbilCmd="LarvaTrain,Train30" Row="0" Column="4"/>'
    units = ('<CUnit id="VSF_Custom" parent="Infestor"/>'
             '<CUnit id="Larva"><CardLayouts index="0">%s</CardLayouts></CUnit>' % buttons)
    abil = '<CAbilTrain id="LarvaTrain"><InfoArray index="Train30"><Unit value="VSF_Custom"/></InfoArray></CAbilTrain>'
    if not has_abil:
        abil = '<CAbilTrain id="VSF_Missing"><InfoArray index="Train30"><Unit value="VSF_Custom"/></InfoArray></CAbilTrain>'
        buttons = buttons.replace('LarvaTrain,Train30', 'VSF_Missing,Train30')
        units = ('<CUnit id="VSF_Custom" parent="Infestor"/>'
                 '<CUnit id="Larva"><CardLayouts index="0">%s</CardLayouts></CUnit>' % buttons)
    xml = '<Catalog>%s%s%s%s%s</Catalog>' % (units, extra_units, abil, extra_abil, extra_effects)
    files = {'Base.SC2Data\\GameData\\ProductionFixture.xml': xml.encode(),
             'MapScript.galaxy': script.encode()}
    if players is not None:
        files['StarSkillForge\\command_cards.json'] = json.dumps({'players': {p: {'hidden_units': h} for p, h in players.items()}}).encode()
    if note:
        files['Design_Note.md'] = note.encode()
    return files


TABLE = '''
void Setup (int p) {
    ownUnit[0] = "VSF_Custom"; ownRole[0] = 1;
    ownUnit[1] = "Infestor"; ownRole[1] = 2;
    gone[0] = "VSF_Removed";
    for (i = 0; i < 2; i += 1) { TechTreeUnitAllow(p, ownUnit[i], false); }
    for (i = 0; i < 2; i += 1) { if (ownRole[i] == p) { TechTreeUnitAllow(p, ownUnit[i], true); } }
    for (i = 0; i < 1; i += 1) { TechTreeUnitAllow(p, gone[i], false); }
}
'''

HELPER = ('<CUnit id="VSF_Helper"><FlagArray index="NoDraw" value="1"/>'
          '<FlagArray index="Unselectable" value="1"/></CUnit>')
SPAWN_UNITS = ('<CUnit id="VSF_Minion"/>'
               '<CUnit id="Roach"><AbilArray Link="VSF_Summon"/><CardLayouts index="0">'
               '<LayoutButtons Face="VSF_Summon" Type="AbilCmd" AbilCmd="VSF_Summon,Execute" Row="2" Column="0"/>'
               '</CardLayouts></CUnit>')
SPAWN_ABIL = '<CAbilEffectTarget id="VSF_Summon"><Effect index="0" value="VSF_SummonSet"/></CAbilEffectTarget>'
SPAWN_FX = ('<CEffectSet id="VSF_SummonSet"><EffectArray value="VSF_SummonCreate"/></CEffectSet>'
            '<CEffectCreateUnit id="VSF_SummonCreate"><SpawnUnit value="VSF_Minion"/></CEffectCreateUnit>')

MODE_UNITS = (
    '<CUnit id="VSF_Mode" parent="Infestor">'
    '<AbilArray Link="VSF_Down"/><CardLayouts index="0">'
    '<LayoutButtons Face="VSF_Down" Type="AbilCmd" AbilCmd="VSF_Down,Execute" Row="2" Column="0"/></CardLayouts></CUnit>'
    '<CUnit id="VSF_ModeBurrowed"><AbilArray Link="VSF_Return"/>'
    '<CardLayouts index="0"><LayoutButtons Face="VSF_Return" Type="AbilCmd" AbilCmd="VSF_Return,Execute" Row="2" Column="0"/>'
    '</CardLayouts></CUnit>')
MODE_ABIL = ('<CAbilMorph id="VSF_Down"><InfoArray index="0"><Unit value="VSF_ModeBurrowed"/></InfoArray></CAbilMorph>'
             '<CAbilMorph id="VSF_Return"><InfoArray index="0"><Unit value="VSF_Mode"/></InfoArray></CAbilMorph>')

SPAWN_TEST = '''
unit ut_Spawn (string ty, int p) {
    UnitCreate(1, ty, 0, p, Point(1.0, 1.0), 0.0);
    return UnitLastCreated();
}
void ut_Step () {
    ut_Spawn("VSF_Custom", 1);
}
'''
REAL_TEST = '''
void ut_Train (int cmd) {
    UnitIssueOrder(u, Order(AbilityCommand("LarvaTrain", cmd)), c_orderQueueReplace);
}
void ut_Step () {
    ut_Train(29);
}
'''


def mutations(c, sub, rewrite):
    def broken():
        p = os.path.join(c, 'Base.SC2Data', 'GameData', 'ProductionFixture.xml')
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'wb') as f:
            f.write(b'<Catalog><CUnit id="VSF_Unproducible" parent="Zergling"/></Catalog>')
    return {'custom unit has no producer command-card button': ('unit_producible', broken)}


def run_tests(ok):
    def test(name, rows, expected=None):
        fails = [m for s, m in rows if s == 'FAIL']
        good = not fails if expected is None else any(expected in m for m in fails)
        ok(good, 'GEN-PROD-01 ' + name + ('' if good else ': ' + repr(rows[:8])))

    test('custom unit produced by its command-card button passes', C.check_files(fixture()))
    test('custom unit without a production button fails', C.check_files(fixture(button=False)), 'VSF_Custom has no producer')
    test('button whose ability is not attached to the producer fails', C.check_files(fixture(has_abil=False)), 'VSF_Custom has no producer')
    test('hidden helper unit is exempt', C.check_files(fixture(extra_units=HELPER)))
    test('visible unit with only one helper flag still fails',
         C.check_files(fixture(extra_units='<CUnit id="VSF_Helper"><FlagArray index="Unselectable" value="1"/></CUnit>')),
         'VSF_Helper has no producer')
    test('unit spawned by an ability on a command card passes',
         C.check_files(fixture(extra_units=SPAWN_UNITS, extra_abil=SPAWN_ABIL, extra_effects=SPAWN_FX)))
    test('spawn effect without a command-card ability does not count',
         C.check_files(fixture(extra_units='<CUnit id="VSF_Minion"/>', extra_effects=SPAWN_FX)), 'VSF_Minion has no producer')
    test('unburrow morph is not production',
         C.check_files(fixture(extra_units=MODE_UNITS, extra_abil=MODE_ABIL)), 'VSF_Mode has no producer')

    hidden = {'1': ['Infestor']}
    test('hidden stock unit that remains producible fails', C.check_files(fixture(players=hidden)), 'stock Infestor')
    test('removed production button fixes the replaced stock unit', C.check_files(fixture(players=hidden, remove_old=True)))
    test('literal script lock fixes the replaced stock unit',
         C.check_files(fixture(players=hidden, script='void Init () { TechTreeUnitAllow(1, "Infestor", false); }')))
    test('commented script lock does not count',
         C.check_files(fixture(players=hidden, script='// void Init () { TechTreeUnitAllow(1, "Infestor", false); }')), 'stock Infestor')
    declared = 'REPLACES: VSF_Custom :: Infestor\n'
    test('declared replacement must remove the stock unit', C.check_files(fixture(note=declared)), 'stock Infestor')

    table_players = {'1': ['Infestor'], '2': ['VSF_Custom']}
    removed = '<CUnit id="VSF_Removed" parent="Zergling"/>'
    test('ownership and removal tables lock stock units and exempt retired custom units',
         C.check_files(fixture(players=table_players, script=TABLE, extra_units=removed)))
    wrong = TABLE.replace('ownRole[1] = 2', 'ownRole[1] = 1')
    test('ownership table that allows the replaced unit to the wrong player fails',
         C.check_files(fixture(players=table_players, script=wrong)), 'stock Infestor')
    unlocked = TABLE.replace('    ownUnit[1] = "Infestor"; ownRole[1] = 2;\n', '')
    rows = C.check_files(fixture(players={'1': [], '2': ['VSF_Custom', 'Infestor']}, script=unlocked))
    test('derived custom unit reveals an unlocked replaced stock unit', rows, 'replaced by VSF_Custom for 1')

    test('documented script-placed unit passes',
         C.check_files(fixture(button=False, note='PRODUCE_OK: VSF_Custom :: placed by the mission at map start\n')))
    test('exception without a reason does not pass',
         C.check_files(fixture(button=False, note='PRODUCE_OK: VSF_Custom ::\n')), 'VSF_Custom has no producer')

    def ut(code):
        return {'UnitTest.galaxy': code.encode()}

    test('unit test that only uses a spawn helper fails',
         C.check_files(fixture(), ut(SPAWN_TEST)), 'only created directly')
    test('unit test that only uses UnitCreate fails',
         C.check_files(fixture(), ut('void ut_Step () { UnitCreate(1, "VSF_Custom", 0, 1, Point(1, 1), 0); }')), 'only created directly')
    test('unit test through the real production command passes', C.check_files(fixture(), ut(SPAWN_TEST + REAL_TEST)))
    test('unit test with the wrong command index fails',
         C.check_files(fixture(), ut(REAL_TEST.replace('ut_Train(29)', 'ut_Train(10)'))), 'VSF_Custom')
    ai = 'void GameAI () { UnitIssueOrder(u, Order(AbilityCommand("LarvaTrain", 29)), c_orderQueueReplace); }\n'
    test('AI production in the embedded game does not count as a unit test',
         C.check_files(fixture(), ut(ai + '// ===== end library =====\n' + SPAWN_TEST)), 'only created directly')
    f = fixture(script=ai + SPAWN_TEST)
    test('prefixed harness is separated when the unit test is checked alone', C.check_files(f, dict(f)), 'only created directly')
    morph = ('<CUnit id="VSF_Evolved"/>'
             '<CUnit id="Hydralisk"><AbilArray Link="VSF_Evolve"/><CardLayouts index="0">'
             '<LayoutButtons Face="VSF_Evolve" Type="AbilCmd" AbilCmd="VSF_Evolve,Execute" Row="0" Column="0"/>'
             '</CardLayouts></CUnit>')
    morph_a = '<CAbilMorph id="VSF_Evolve"><InfoArray index="0"><Unit value="VSF_Evolved"/></InfoArray></CAbilMorph>'
    morph_test = REAL_TEST + '''
void ut_Morph (string abil) {
    UnitIssueOrder(u, Order(AbilityCommand(abil, 0)), c_orderQueueReplace);
}
void ut_MorphStep () { ut_Morph("VSF_Evolve"); }
'''
    test('morph production and its unit test pass',
         C.check_files(fixture(extra_units=morph, extra_abil=morph_a), ut(morph_test)))
    test('malformed catalog fails', C.check_files({'Base.SC2Data/GameData/UnitData.xml': b'<Catalog>'}), 'cannot read GameData')

    import checks
    import check_mod
    ok('unit_producible' in checks.REGISTRY and checks.REGISTRY['unit_producible']['rules'] == ['GEN-PROD-01'],
       'GEN-PROD-01 is registered for map checks')
    ok('CPROD' in inspect.getsource(check_mod.run) and 'checks_producible' in inspect.getsource(check_mod.main),
       'GEN-PROD-01 is called by check_mod.py')


if __name__ == '__main__':
    results = []
    def ok(cond, msg):
        results.append(bool(cond))
        print(('PASS ' if cond else 'FAIL ') + msg)
    run_tests(ok)
    print('selftest_producible: %d FAIL of %d' % (results.count(False), len(results)))
    sys.exit(0 if all(results) else 1)
