"""Regression fixtures for repeated AI waves, caster abilities, periodic budgets, decision logs and AI economy."""
import os, sys, tempfile, types

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
for _p in ('tools', os.path.join('tools', 'checks'), os.path.join('tools', 'lib')):
    if os.path.join(ROOT, _p) not in sys.path: sys.path.insert(0, os.path.join(ROOT, _p))

ATTACK = 'UnitGroupIssueOrder(army, OrderTargetingPoint(AbilityCommand("attack", 0), fx_target), c_orderQueueReplace);'

WAVE_ONCE = r'''
bool fx_waveLaunched = false;
void fx_Wave (int p) {
    unitgroup army = fx_Army(p);
    if (fx_waveLaunched) { return; }
    UnitGroupIssueOrder(army, OrderTargetingPoint(AbilityCommand("attack", 0), fx_target), c_orderQueueReplace);
    fx_waveLaunched = true;
}
'''

WAVE_NEG = r'''
bool[16] fx_attackDone;
void fx_Wave (int p) {
    unitgroup army = fx_Army(p);
    if (!fx_attackDone[p]) {
        UnitGroupIssueOrder(army, OrderTargetingPoint(AbilityCommand("attack", 0), fx_target), c_orderQueueReplace);
        fx_attackDone[p] = true;
    }
}
'''.replace('!fx_attackDone[p]', '!fx_attackDone').replace('bool[16] fx_attackDone;', 'bool fx_attackDone = false;') \
   .replace('fx_attackDone[p] = true;', 'fx_attackDone = true;')

WAVE_CYCLE = r'''
bool fx_waveLaunched = false;
void fx_Wave (int p) {
    unitgroup army = fx_Army(p);
    if (fx_waveLaunched) { return; }
    UnitGroupIssueOrder(army, OrderTargetingPoint(AbilityCommand("attack", 0), fx_target), c_orderQueueReplace);
    fx_waveLaunched = true;
}
void fx_Regroup (int p) { fx_waveLaunched = false; }
'''

WAVE_MISSION = r'''
bool fx_introDone = false;
void fx_Intro () {
    if (fx_introDone) { return; }
    fx_introDone = true;
}
'''

PERIODIC = r'''
trigger fx_tick;
const fixed fx_interval = 0.5;
void fx_Step () {
    int i;
    unitgroup all = UnitGroup(null, c_playerAny, RegionEntireMap(), UnitFilterStr("-;Dead"), 0);
    for (i = 1; i <= UnitGroupCount(all, c_unitCountAlive); i += 1) { fx_Visit(UnitGroupUnit(all, i)); }
}
bool fx_OnTick (bool testConds, bool runActions) { fx_Step(); return true; }
void fx_Init () {
    fx_tick = TriggerCreate("fx_OnTick");
    TriggerAddEventTimePeriodic(fx_tick, fx_interval, c_timeGame);
}
'''

REUSED = r'''
void fx_Cheap () {}
bool fx_OnCheap (bool testConds, bool runActions) { fx_Cheap(); return true; }
bool fx_OnFast (bool testConds, bool runActions) {
    unitgroup all = UnitGroup(null, 2, RegionEntireMap(), null, 0);
    UnitGroupIssueOrder(all, OrderTargetingPoint(AbilityCommand("move", 0), fx_home), c_orderQueueReplace);
    return true;
}
void fx_Init () {
    trigger tr;
    tr = TriggerCreate("fx_OnFast"); TriggerAddEventTimePeriodic(tr, 1.0, c_timeGame);
    tr = TriggerCreate("fx_OnCheap"); TriggerAddEventTimePeriodic(tr, 30.0, c_timeGame);
}
'''

EVENTS = r'''
int fx_evtIdx = 0;
void fx_LogEvt (string s) {
    fx_evtBuf[fx_evtIdx] = s;
    fx_evtIdx = ModI(fx_evtIdx + 1, 80);
    BankValueSetFromString(fx_bank, "Events", IntToString(fx_evtIdx), s);
}
'''

EVENTS_ALL = r'''
int fx_evtIdx = 0;
void fx_LogEvt (string s) {
    fx_evtIdx += 1;
    BankValueSetFromString(fx_bank, "Events", IntToString(fx_evtIdx), s);
}
'''

DECISIONS = r'''
void fx_Wave (int p) {
    unitgroup army = fx_Army(p);
    UnitGroupIssueOrder(army, OrderTargetingPoint(AbilityCommand("attack", 0), fx_target), c_orderQueueReplace);
    BankValueSetFromString(fx_bank, "Decisions", "D1", "WAVE_LAUNCH");
}
'''

ECONOMY = r'''
void fx_AIEconomy (int p) {
    int mins = PlayerGetPropertyInt(p, c_playerPropMinerals);
    if (mineralWorkers[p] >= 16 && mins >= 100) {
        unit gey = fx_FreeGeyser(p);
        UnitIssueOrder(u, OrderTargetingUnit(AbilityCommand("ZergBuild", 2), gey), c_orderQueueReplace);
    }
}
'''

TRANSFER = r'''
void fx_AIEconomy (int p) {
    if (UnitOrderCount(u) == 0) { fx_Idle(u); }
    else {
        if (UnitGetType(OrderGetTargetUnit(UnitOrder(u, 0))) != "Extractor") {
            UnitIssueOrder(u, OrderTargetingUnit(AbilityCommand("DroneHarvest", 0), fx_PickExtractor(p)), c_orderQueueReplace);
        }
    }
}
'''

DETECTOR = r'''
void fx_AITrain (int p) {
    UnitCreate(1, "Zergling", 0, p, fx_home, 0.0);
    UnitCreate(1, "Overseer", 0, p, fx_home, 0.0);
}
void fx_InitEnemies () { UnitCreate(1, "DarkTemplar", 0, 2, fx_enemy, 0.0); }
'''

CASTER_SCRIPT = r'''
void fx_AIStep (int p) {
    UnitCreate(1, "FX_Caster", 0, p, fx_home, 0.0);
    UnitGroupIssueOrder(army, OrderTargetingPoint(AbilityCommand("attack", 0), fx_target), c_orderQueueReplace);
}
'''


def cat(unit_abils, ability_xml):
    unit = '<Catalog><CUnit id="FX_Caster">%s</CUnit></Catalog>' % ''.join(
        '<AbilArray Link="%s"/>' % a for a in unit_abils)
    return {'Base.SC2Data\\GameData\\UnitData.xml': unit.encode(),
            'Base.SC2Data\\GameData\\AbilData.xml': ('<Catalog>%s</Catalog>' % ability_xml).encode()}


MANUAL = '<CAbilEffectInstant id="FX_Spell"><Effect index="0" value="FX_Effect"/></CAbilEffectInstant>'


def context(src, extra=None, d=None):
    files = {'MapScript.galaxy': src.encode()}
    files.update(extra or {})
    return types.SimpleNamespace(files=files, script=src, manifest={}, dir=d)


def state(rows):
    states = [s for s, _ in rows]
    if 'FAIL' in states: return 'FAIL'
    if 'WARN' in states: return 'WARN'
    return 'PASS' if states else 'NONE'


def cases():
    out = []
    def add(name, chk, expected, src, extra=None, notes=None):
        out.append((name, chk, expected, src, extra, notes))

    t = 'ai_wave_terminal'; p = 'ai_periodic_budget'; d = 'ai_decision_log'; c = 'ai_caster_abilities'; e = 'ai_economy'
    add('repeating attack cycle resets its flag', t, 'PASS', WAVE_CYCLE)
    add('unrelated one-time intro', t, 'PASS', WAVE_MISSION + WAVE_CYCLE)
    add('attack stops after first wave', t, 'FAIL', WAVE_ONCE)
    add('negative guard allows only first attack', t, 'FAIL', WAVE_NEG)

    add('frequent local scan', p, 'PASS', PERIODIC.replace('RegionEntireMap()', 'RegionCircle(fx_home, 12.0)'))
    add('infrequent whole-map scan', p, 'PASS', PERIODIC.replace('0.5', '10.0'))
    add('bounded whole-map scan', p, 'PASS', PERIODIC.replace('UnitFilterStr("-;Dead"), 0', 'UnitFilterStr("-;Dead"), 12'))
    add('count-only whole-map query', p, 'PASS', r'''
bool fx_End (bool testConds, bool runActions) {
    return UnitGroupCount(UnitGroup(null, 2, RegionEntireMap(), null, 0), c_unitCountAlive) == 0;
}
void fx_Init () { TriggerAddEventTimePeriodic(TriggerCreate("fx_End"), 2.0, c_timeGame); }
''')
    add('documented periodic exception', p, 'PASS', '// AI_PERIODIC_OK: fx_OnTick :: fixed group of at most four scripted units\n' + PERIODIC)
    add('frequent unbounded whole-map scan', p, 'FAIL', PERIODIC)
    add('reused trigger variable', p, 'FAIL', REUSED)
    add('inline periodic trigger', p, 'FAIL', PERIODIC.replace('TriggerAddEventTimePeriodic(fx_tick,', 'TriggerAddEventTimePeriodic(TriggerCreate("fx_OnTick"),'))
    add('repeating timer scan', p, 'FAIL', PERIODIC.replace(
        'TriggerAddEventTimePeriodic(fx_tick, fx_interval, c_timeGame);',
        'TriggerAddEventTimer(fx_tick, fx_timer); TimerStart(fx_timer, 1.0, true, c_timeGame);'))
    add('bank saved with frequent AI work', p, 'WARN',
        PERIODIC.replace('fx_Visit(UnitGroupUnit(all, i));', 'fx_Visit(UnitGroupUnit(all, i));')
        .replace('RegionEntireMap()', 'RegionCircle(fx_home, 12.0)')
        .replace('void fx_Step', 'void fx_AIStep').replace('fx_Step()', 'fx_AIStep()')
        .replace('int i;', 'int i; BankSave(fx_bank);'))

    add('decision reasons and complete event log', d, 'PASS', DECISIONS + EVENTS_ALL)
    add('missing decision reasons', d, 'WARN', DECISIONS.replace('"WAVE_LAUNCH"', '"x"'))
    add('event log keeps only last events', d, 'FAIL', DECISIONS + EVENTS)
    add('event modulo ring', d, 'FAIL', DECISIONS + EVENTS.replace('ModI(fx_evtIdx + 1, 80)', '(fx_evtIdx + 1) % 80'))
    add('event reset ring', d, 'FAIL', DECISIONS + EVENTS.replace('fx_evtIdx = ModI(fx_evtIdx + 1, 80);',
        'fx_evtIdx += 1; if (fx_evtIdx >= 80) { fx_evtIdx = 0; }'))

    add('caster ability is autocast', c, 'PASS', CASTER_SCRIPT,
        cat(['FX_Spell'], '<CAbilEffectInstant id="FX_Spell"><Flags index="AutoCast" value="1"/><Flags index="AutoCastOn" value="1"/></CAbilEffectInstant>'))
    add('caster ability is issued by script', c, 'PASS',
        CASTER_SCRIPT.replace('UnitCreate(1,', 'UnitIssueOrder(u, Order(AbilityCommand("FX_Spell", 0)), c_orderQueueReplace);\n    UnitCreate(1,'),
        cat(['FX_Spell'], MANUAL))
    add('unused caster ability', c, 'FAIL', CASTER_SCRIPT, cat(['FX_Spell'], MANUAL))
    add('unused inherited caster ability', c, 'FAIL', CASTER_SCRIPT,
        cat(['FX_Spell'], '<CAbilEffectTarget id="FX_Spell" parent="FungalGrowth"/>'))
    add('autocast initially disabled', c, 'FAIL', CASTER_SCRIPT,
        cat(['FX_Spell'], '<CAbilEffectInstant id="FX_Spell"><Flags index="AutoCast" value="1"/><Flags index="AutoCastOn" value="0"/></CAbilEffectInstant>'))
    add('basic and morph abilities are not spells', c, 'PASS', CASTER_SCRIPT,
        cat(['move', 'FX_Morph'], '<CAbilMorph id="FX_Morph"/>'))
    add('documented player-only caster ability', c, 'PASS', CASTER_SCRIPT, cat(['FX_Spell'], MANUAL),
        'AI_CASTER_OK: FX_Spell :: this ability is reserved for the human player\n')

    add('gas waits for mineral workers', e, 'PASS', ECONOMY)
    add('gas starts from stored minerals alone', e, 'FAIL', ECONOMY.replace('mineralWorkers[p] >= 16 && ', ''))
    add('mineral workers move to gas by ratio', e, 'PASS', TRANSFER.replace('if (UnitGetType', 'if (mineralWorkerRatio > 0 && UnitGetType'))
    add('mineral workers move to gas without ratio', e, 'FAIL', TRANSFER)
    add('AI trains detection', e, 'PASS', DETECTOR)
    add('AI has no detection against hidden enemies', e, 'WARN',
        DETECTOR.replace('    UnitCreate(1, "Overseer", 0, p, fx_home, 0.0);\n', ''))

    from selftest_ai import CASES
    bad_defense = CASES['unfiltered defense exits the update'][2]
    add('documented defense override', 'ai_defense_readiness', 'PASS', bad_defense, None,
        'AI_DEFENSE_OK: fx_AttackWave :: the defender retreats whenever any enemy enters the sanctum\n')
    add('defense override for another function', 'ai_defense_readiness', 'FAIL', bad_defense, None,
        'AI_DEFENSE_OK: fx_Other :: unrelated exception\n')
    add('defense override without reason', 'ai_defense_readiness', 'FAIL', bad_defense, None,
        'AI_DEFENSE_OK: fx_AttackWave ::\n')
    return out


def run_tests(ok):
    import checks as K
    for name, chk, expected, src, extra, notes in cases():
        with tempfile.TemporaryDirectory() as tmp:
            if notes is not None:
                folder = os.path.join(tmp, 'map'); os.mkdir(folder)
                with open(os.path.join(folder, 'Design_Note.md'), 'w', encoding='utf-8') as fh: fh.write(notes)
            else:
                folder = tmp
            try:
                rows = K.REGISTRY[chk]['fn'](context(src, extra, folder))
                got = state(rows)
            except Exception as ex:
                rows = repr(ex); got = 'CRASH'
            ok(got == expected, 'AI lesson check %s: %s -> %s%s' % (chk, name, expected, '' if got == expected else ' (got %s)' % (rows,)))


def mutations(c, rewrite):
    path = os.path.join(c, 'MapScript.galaxy')

    def add_catalog(name, entry):
        folder = os.path.join(c, 'Base.SC2Data', 'GameData')
        os.makedirs(folder, exist_ok=True)
        f = os.path.join(folder, name)
        if os.path.exists(f):
            rewrite(f, lambda t: t.replace('</Catalog>', entry + '</Catalog>', 1))
        else:
            with open(f, 'w', encoding='utf-8') as fh:
                fh.write('<Catalog>' + entry + '</Catalog>')

    def make(source, catalog=False):
        def run():
            rewrite(path, lambda t: t + '\n' + source)
            if catalog:
                add_catalog('UnitData.xml', '<CUnit id="FX_Caster"><AbilArray Link="FX_Spell"/></CUnit>')
                add_catalog('AbilData.xml', MANUAL)
        return run

    return {
        'AI: attack stops after first wave': ('ai_wave_terminal', make(WAVE_ONCE)),
        'AI: caster ability never used': ('ai_caster_abilities', make(CASTER_SCRIPT, True)),
        'AI: frequent whole-map scan': ('ai_periodic_budget', make(PERIODIC)),
        'AI: event log keeps only last events': ('ai_decision_log', make(DECISIONS + EVENTS)),
        'AI: gas before mineral workers': ('ai_economy', make(ECONOMY.replace('mineralWorkers[p] >= 16 && ', ''))),
    }


if __name__ == '__main__':
    import checks  # noqa: F401
    failed = []
    def report(cond, msg):
        print(('PASS ' if cond else 'FAIL ') + msg)
        if not cond: failed.append(msg)
    run_tests(report)
    print('selftest_ai_lessons: %d FAIL' % len(failed))
    sys.exit(1 if failed else 0)
