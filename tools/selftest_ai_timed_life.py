#!/usr/bin/env python3
"""Selftest for GEN-AI-28: AI timed-life spawns need dedicated attack orders."""
import contextlib, io, json, os, runpy, subprocess, sys, tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path[:0] = [os.path.join(ROOT, 'tools'), os.path.join(ROOT, 'tools', 'checks'), os.path.join(ROOT, 'tools', 'lib')]
import checks as K
from sc2forge import mpq, reader

CHECK = 'ai_timed_life_attack'
UNIT = '<CUnit id="FX_Summon" parent="Roach"><WeaponArray Link="NeedleClaws"/><BehaviorArray Link="FX_Life"/></CUnit>'
PLAIN = '<CUnit id="FX_Summon" parent="Roach"><WeaponArray Link="NeedleClaws"/></CUnit>'
LIFE = '<CBehaviorBuff id="FX_Life" parent="TimedLife"><Duration value="30"/></CBehaviorBuff>'
CUSTOM_LIFE = '<CBehaviorBuff id="FX_Life"><Duration value="30"/><ExpireEffect value="FX_End"/></CBehaviorBuff>'
SPAWN = '<CEffectCreateUnit id="FX_Spawn"><SpawnUnit value="FX_Summon"/></CEffectCreateUnit>'
APPLY = '<CEffectApplyBehavior id="FX_Apply"><Behavior value="FX_Life"/></CEffectApplyBehavior>'
END = '<CEffectDamage id="FX_End"><Flags index="Kill" value="1"/></CEffectDamage>'
ATTACK = 'UnitIssueOrder(u, OrderTargetingPoint(AbilityCommand("attack", 0), fx_target), c_orderQueueReplace);'
BASE = r'''
void fx_AIStep (int p) {
    unitgroup army = UnitGroup(null, p, RegionEntireMap(), null, 0);
    UnitGroupIssueOrder(army, OrderTargetingPoint(AbilityCommand("move", 0), fx_home), c_orderQueueReplace);
}
void fx_AIWave (int p) {
    unit u = fx_leader[p];
    UnitIssueOrder(u, OrderTargetingPoint(AbilityCommand("attack", 0), fx_target), c_orderQueueReplace);
}
'''
BY_BEHAVIOR = '''
bool fx_IsTemporary (unit u) {
    return UnitBehaviorCount(u, "FX_Life") > 0;
}
void fx_Send (unit u) {
    ATTACK_ORDER
}
void fx_Control (unit u) {
    if (fx_IsTemporary(u)) { fx_Send(u); }
}
'''.replace('ATTACK_ORDER', ATTACK)
BY_TYPE = '''
void fx_Control (unit u) {
    string ty = UnitGetType(u);
    if (ty == "FX_Summon") {
        ATTACK_ORDER
    }
}
'''.replace('ATTACK_ORDER', ATTACK)


def catalog(**entries):
    data = {'Unit': UNIT, 'Behavior': LIFE, 'Effect': SPAWN, 'Abil': '', 'Upgrade': ''}
    data.update(entries)
    return {'Base.SC2Data\\GameData\\%sData.xml' % k: ('<Catalog>%s</Catalog>' % v).encode()
            for k, v in data.items()}


def mutations(c, sub, rewrite):
    def broken():
        folder = os.path.join(c, 'Base.SC2Data', 'GameData')
        os.makedirs(folder, exist_ok=True)
        for name, data in catalog().items():
            p = os.path.join(c, *name.split('\\'))
            if os.path.exists(p):
                entry = data.decode()[len('<Catalog>'):-len('</Catalog>')]
                rewrite(p, lambda t, entry=entry: t.replace('</Catalog>', entry + '</Catalog>', 1))
            else:
                with open(p, 'wb') as fh: fh.write(data)
        rewrite(os.path.join(c, 'MapScript.galaxy'), lambda t: t + '\n' + BASE)
    return {'AI: timed-life spawn without an attack order': (CHECK, broken)}


def cases():
    out = []

    def add(name, expected, script=BASE, data=None, note=None, players='default', count=None):
        out.append(dict(name=name, expected=expected, script=script,
                        data=catalog() if data is None else data, note=note, players=players,
                        count=count if count is not None else (1 if expected == 'FAIL' else 0)))

    add('behaviour check sends the unit to attack', 'PASS', BASE + BY_BEHAVIOR)
    add('unit type comparison sends the unit to attack', 'PASS', BASE + BY_TYPE)
    add('no dedicated handling', 'FAIL')
    add('behaviour check only in a comment', 'FAIL',
        BASE + '\n/*' + BY_BEHAVIOR + '*/\n')
    add('behaviour check sends the unit to rally', 'FAIL',
        BASE + BY_BEHAVIOR.replace('AbilityCommand("attack", 0)', 'AbilityCommand("move", 0)'))
    add('recognition without any order', 'FAIL',
        BASE + 'void fx_Control (unit u) { if (UnitBehaviorCount(u, "FX_Life") > 0) { fx_Count(u); } }')
    add('excluding the unit from the army is not an attack handler', 'FAIL',
        BASE + '''
void fx_ArmyAttack (int p) {
    unit u = fx_leader[p];
    if (UnitBehaviorCount(u, "FX_Life") > 0) { return; }
    UnitIssueOrder(u, OrderTargetingPoint(AbilityCommand("attack", 0), fx_target), c_orderQueueReplace);
}
''')
    add('list of unit types sends the unit to attack', 'PASS', BASE + ('''
string[2] fx_temporary;
void fx_ListInit () { fx_temporary[0] = "FX_Summon"; }
void fx_Control (unit u, int i) {
    if (UnitGetType(u) == fx_temporary[i]) { ATTACK_ORDER }
}
'''.replace('ATTACK_ORDER', ATTACK)))
    add('group of the unit type receives an attack order', 'PASS', BASE + '''
const string fx_kind = "FX_Summon";
void fx_Control (int p) {
    unitgroup g = UnitGroup(fx_kind, p, RegionEntireMap(), null, 0);
    UnitGroupIssueOrder(g, OrderTargetingPoint(AbilityCommand("attack", 0), fx_target), c_orderQueueReplace);
}
''')
    add('behaviour-change trigger sends the unit to attack', 'PASS', BASE + ('''
bool fx_OnLife (bool testConds, bool runActions) {
    unit u = EventUnit();
    ATTACK_ORDER
    return true;
}
void fx_TriggerInit () {
    trigger tr = TriggerCreate("fx_OnLife");
    TriggerAddEventUnitBehaviorChange(tr, null, "FX_Life", c_unitBehaviorChangeCreate);
}
'''.replace('ATTACK_ORDER', ATTACK)))
    add('script-created unit attacks immediately', 'PASS', BASE + '''
void fx_AICreate (int p) {
    UnitCreate(1, "FX_Summon", 0, p, fx_home, 0.0);
    unit u = UnitLastCreated();
    UnitIssueOrder(u, OrderTargetingPoint(AbilityCommand("attack", 0), fx_target), c_orderQueueReplace);
}
''')

    custom = catalog(Behavior=CUSTOM_LIFE, Effect=SPAWN + END)
    add('custom lethal expiration without handling', 'FAIL', BASE, custom)
    add('custom lethal expiration with handling', 'PASS', BASE + BY_BEHAVIOR, custom)
    add('lethal expiration through an effect set', 'FAIL', BASE,
        catalog(Behavior=CUSTOM_LIFE.replace('FX_End', 'FX_EndSet'),
                Effect=SPAWN + END + '<CEffectSet id="FX_EndSet"><EffectArray value="FX_End"/></CEffectSet>'))
    add('inherited unit timer', 'FAIL', BASE,
        catalog(Unit=UNIT.replace('id="FX_Summon"', 'id="FX_Base"') + '<CUnit id="FX_Summon" parent="FX_Base"/>'))
    add('removed inherited timer', 'PASS', BASE,
        catalog(Unit=UNIT.replace('id="FX_Summon"', 'id="FX_Base"') +
                '<CUnit id="FX_Summon" parent="FX_Base"><BehaviorArray index="0" removed="1"/></CUnit>'))
    add('inherited timer overridden to a harmless expiration', 'PASS', BASE,
        catalog(Behavior=LIFE.replace('</CBehaviorBuff>', '<ExpireEffect value=""/></CBehaviorBuff>')))

    spawned = '<CEffectCreateUnit id="FX_Spawn"><SpawnUnit value="FX_Summon"/><SpawnEffect value="FX_Apply"/></CEffectCreateUnit>'
    add('timer applied by spawn effect', 'FAIL', BASE, catalog(Unit=PLAIN, Effect=spawned + APPLY))
    add('timer applied by spawn effect and handled', 'PASS', BASE + BY_BEHAVIOR,
        catalog(Unit=PLAIN, Effect=spawned + APPLY))
    add('delayed timer after spawning', 'FAIL', BASE,
        catalog(Unit=PLAIN,
                Behavior=LIFE + '<CBehaviorBuff id="FX_Emerge"><Duration value="2"/><FinalEffect value="FX_Apply"/></CBehaviorBuff>',
                Effect=spawned.replace('FX_Apply', 'FX_Start') + APPLY +
                '<CEffectApplyBehavior id="FX_Start"><Behavior value="FX_Emerge"/></CEffectApplyBehavior>'))
    add('cloned stock spawn applies a stock timer', 'FAIL', BASE,
        catalog(Unit='', Behavior='', Effect='<CEffectCreateUnit id="FX_Spawn" parent="BroodlingEscortCU"><SpawnUnit value="Broodling"/></CEffectCreateUnit>'))
    add('training ability applies a timer', 'FAIL', BASE,
        catalog(Unit=PLAIN, Effect=APPLY,
                Abil='<CAbilTrain id="FX_Train"><InfoArray index="Train1" Unit="FX_Summon" Effect="FX_Apply"/></CAbilTrain>'))
    add('script adds a timer to a created unit', 'FAIL', BASE + '''
void fx_AICreate (int p) {
    UnitCreate(1, "FX_Summon", 0, p, fx_home, 0.0);
    UnitBehaviorAdd(UnitLastCreated(), "FX_Life", null, 1);
}
''', catalog(Unit=PLAIN, Effect=''))
    add('upgrade adds a timer', 'FAIL', BASE,
        catalog(Unit=PLAIN, Upgrade='<CUpgrade id="FX_Upgrade"><EffectArray Reference="Unit,FX_Summon,BehaviorArray,0" Value="FX_Life"/></CUpgrade>'))

    second = '<CUnit id="FX_Second" parent="Roach"><BehaviorArray Link="FX_Life2"/></CUnit>'
    two = catalog(Unit=UNIT + second,
                  Behavior=LIFE + '<CBehaviorBuff id="FX_Life2" parent="TimedLife"><Duration value="10"/></CBehaviorBuff>',
                  Effect=SPAWN + '<CEffectCreateUnit id="FX_Spawn2"><SpawnUnit value="FX_Second"/></CEffectCreateUnit>')
    add('second timed unit remains unhandled', 'FAIL', BASE + BY_BEHAVIOR, two)
    add('both timed units handled', 'PASS', BASE + BY_BEHAVIOR + BY_TYPE.replace('FX_Summon', 'FX_Second'), two)

    buff = '<CBehaviorBuff id="FX_Life"><Duration value="30"/><Modification MoveSpeedMultiplier="1.5"/></CBehaviorBuff>'
    add('temporary buff that does not end the unit', 'PASS', BASE, catalog(Behavior=buff))
    add('lethal buff applied to existing army units', 'PASS', BASE,
        catalog(Unit=PLAIN, Behavior=CUSTOM_LIFE,
                Effect=SPAWN + END + '<CEffectApplyBehavior id="FX_Apply"><WhichUnit Value="Target"/><Behavior value="FX_Life"/></CEffectApplyBehavior>'))
    add('timer applied to the caster is not a spawned lifetime', 'PASS', BASE,
        catalog(Unit=PLAIN, Effect=spawned + APPLY.replace('<Behavior', '<WhichUnit Value="Caster"/><Behavior')))
    add('immobile timed structure', 'PASS', BASE,
        catalog(Unit=UNIT.replace('</CUnit>', '<Attributes index="Structure" value="1"/></CUnit>')))
    worker = '<CUnit id="FX_Summon" parent="MULE"><BehaviorArray Link="FX_Life"/></CUnit>'
    add('timed worker without weapons', 'PASS', BASE, catalog(Unit=worker))
    add('unused timed unit', 'PASS', BASE, catalog(Effect=''))
    human = BASE + '\nvoid fx_CreateForHuman () { UnitCreate(1, "FX_Summon", 0, 1, fx_home, 0.0); }\n'
    add('unit spawned only for the human player', 'PASS', human, catalog(Effect=''))
    add('unit spawned for human and computer players', 'FAIL',
        human + '\nvoid fx_AICreate () { UnitCreate(1, "FX_Summon", 0, 2, fx_home, 0.0); }\n', catalog(Effect=''))
    add('precursor object', 'PASS', BASE,
        catalog(Unit=PLAIN, Effect=spawned.replace('</CEffectCreateUnit>', '<CreateFlags index="Precursor" value="1"/></CEffectCreateUnit>') + APPLY))
    add('map without computer players', 'PASS', BASE, players='human')
    add('map without custom AI', 'PASS', 'void fx_Init () {}', players='melee')
    bad = catalog()
    bad['Base.SC2Data\\GameData\\BehaviorData.xml'] = b'<Catalog><CBehaviorBuff'
    add('malformed catalog fails', 'FAIL', BASE, bad)

    add('documented exception for this unit', 'PASS', BASE,
        note='AI_TIMED_LIFE_OK: FX_Summon :: this unit is a scripted escort with its own route')
    add('exception for another unit', 'FAIL', BASE,
        note='AI_TIMED_LIFE_OK: FX_Other :: this unit is a scripted escort with its own route')
    add('exception without a reason', 'FAIL', BASE, note='AI_TIMED_LIFE_OK: FX_Summon ::')
    add('wildcard exception', 'FAIL', BASE,
        note='AI_TIMED_LIFE_OK: * :: this unit is a scripted escort with its own route')
    return out


def build_base(tmp):
    folder = os.path.join(tmp, 'base')
    os.makedirs(folder)
    p = os.path.join(folder, 'Fixture.SC2Map')
    with contextlib.redirect_stdout(io.StringIO()):
        runpy.run_path(os.path.join(ROOT, 'tests', 'fixtures', 'good_mission.py'))['make']().build(p, tts=False)
    return p, dict(reader.read_archive(p))


def merge_catalog(files, data):
    for name, raw in data.items():
        if name in files and raw != b'<Catalog><CBehaviorBuff':
            old = files[name].decode('utf-8-sig')
            entry = raw.decode('utf-8')[len('<Catalog>'):-len('</Catalog>')]
            files[name] = old.replace('</Catalog>', entry + '</Catalog>', 1).encode('utf-8')
        else:
            files[name] = raw


def fixture(base, case):
    files = dict(base)
    files['MapScript.galaxy'] = b'include "TriggerLibs/NativeLib"\n' + case['script'].encode('utf-8')
    merge_catalog(files, case['data'])
    mk = next(n for n in files if n.endswith('manifest.json'))
    manifest = json.loads(files[mk])
    if case['players'] == 'human':
        for p in manifest['players']:
            if p.get('control') == 'computer': p['control'] = 'user'
    elif case['players'] == 'melee':
        for p in manifest['players']:
            if p.get('control') == 'computer': p['ai'] = 'melee'
    files[mk] = json.dumps(manifest).encode('utf-8')
    if case['note'] is not None:
        files['Design_Note.md'] = case['note'].encode('utf-8')
    return files


def run_tests(ok):
    ok(CHECK in K.REGISTRY and K.REGISTRY[CHECK]['rules'] == ['GEN-AI-28'],
       'GEN-AI-28 is registered for map checks')
    import check_mod
    with tempfile.TemporaryDirectory() as tmp:
        base_path, base = build_base(tmp)
        folder = os.path.join(tmp, 'case')
        os.makedirs(folder)
        path = os.path.join(folder, 'Fixture.SC2Map')

        def evaluate(files, target=path):
            mpq.write(target, files, prefer_stormlib=False)
            return K.REGISTRY[CHECK]['fn'](K.Ctx(target))

        rows = K.REGISTRY[CHECK]['fn'](K.Ctx(base_path))
        ok([r[0] for r in rows] == ['PASS'] and 'no unhandled timed-life' in rows[0][1],
           'GEN-AI-28 generated base map passes (%s)' % rows)

        fixtures = {}
        for case in cases():
            files = fixture(base, case)
            fixtures[case['name']] = files
            try:
                rows = evaluate(files)
            except Exception as ex:
                ok(False, 'GEN-AI-28 %s crashed: %r' % (case['name'], ex))
                continue
            fails = [m for st, m in rows if st == 'FAIL']
            warns = [m for st, m in rows if st == 'WARN']
            good = len(fails) == case['count'] and not warns
            if case['expected'] == 'PASS':
                good = good and bool(rows) and all(st == 'PASS' for st, _ in rows)
            else:
                needle = 'cannot parse catalog XML' if case['name'] == 'malformed catalog fails' else 'but the AI script has no'
                good = good and all('GEN-AI-28' in m and needle in m for m in fails)
                unit = 'FX_Second' if case['name'] == 'second timed unit remains unhandled' else (
                    'Broodling' if case['name'] == 'cloned stock spawn applies a stock timer' else 'FX_Summon')
                if case['name'] != 'malformed catalog fails':
                    good = good and all(('unit %s ' % unit) in m and 'Data.xml' in m for m in fails)
            if case['name'] == 'documented exception for this unit':
                good = good and any('accepted by design note AI_TIMED_LIFE_OK' in m for _, m in rows)
            ok(good, 'GEN-AI-28 %s -> %s%s' % (case['name'], case['expected'], '' if good else ' (got %s)' % rows))

        bad = fixtures['no dedicated handling']
        good_files = fixtures['behaviour check sends the unit to attack']

        foreign = os.path.join(tmp, 'Design_Note.md')
        with open(foreign, 'w', encoding='utf-8') as fh:
            fh.write('AI_TIMED_LIFE_OK: FX_Summon :: this unit is a scripted escort with its own route\n')
        rows = evaluate(bad)
        ok(len([1 for st, m in rows if st == 'FAIL' and 'unit FX_Summon ' in m]) == 1,
           'GEN-AI-28 exception outside this build does not apply (%s)' % rows)

        split = dict(good_files)
        split['MapScript.galaxy'] = b'include "TriggerLibs/NativeLib"\n' + BASE.encode()
        split['Base.SC2Data\\TriggerLibs\\FixtureLife.galaxy'] = BY_BEHAVIOR.encode()
        rows = evaluate(split)
        ok([st for st, _ in rows] == ['PASS'], 'GEN-AI-28 handler in a separate Galaxy file passes (%s)' % rows)

        for label, files, expected in (('bad', bad, 1), ('good', good_files, 0)):
            mpq.write(path, files, prefer_stormlib=False)
            report_path = os.path.join(tmp, label + '.json')
            subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'checks', 'run_all.py'), path,
                            '--map-only', '--json', report_path], capture_output=True, text=True)
            with open(report_path, encoding='utf-8') as fh:
                report = [r for r in json.load(fh) if r['check'] == CHECK]
            fails = [r for r in report if r['status'] == 'FAIL']
            ok(len(report) == 1 and len(fails) == expected and
               all(r['rules'] == ['GEN-AI-28'] for r in report),
               'GEN-AI-28 run_all.py reports %d failure(s) for the %s generated map (%s)' % (expected, label, report))

            mod = os.path.join(tmp, label, 'Fixture.SC2Mod')
            os.makedirs(mod)
            for name in list(catalog()) + ['MapScript.galaxy']:
                p = os.path.join(mod, *name.split('\\'))
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, 'wb') as fh: fh.write(files[name])
            mod_rows = [r for r in check_mod.run(mod) if 'GEN-AI-28' in r[1]]
            ok(len(mod_rows) == expected and all(r[0] == 'FAIL' and 'unit FX_Summon ' in r[1] for r in mod_rows),
               'GEN-AI-28 check_mod.py reports %d failure(s) for the %s mod (%s)' % (expected, label, mod_rows))


if __name__ == '__main__':
    results = []

    def report(cond, msg):
        results.append(bool(cond))
        print(('PASS ' if cond else 'FAIL ') + str(msg))

    run_tests(report)
    print('selftest_ai_timed_life: %d FAIL of %d' % (results.count(False), len(results)))
    sys.exit(0 if all(results) else 1)
