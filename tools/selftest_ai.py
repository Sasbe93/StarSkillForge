"""Synthetic Galaxy fixtures for the custom AI checks (tools/checks/checks_ai.py)."""
import os, sys, types

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
for _p in ('tools', os.path.join('tools', 'checks'), os.path.join('tools', 'lib')):
    if os.path.join(ROOT, _p) not in sys.path: sys.path.insert(0, os.path.join(ROOT, _p))

PERMISSIONS = r'''
const int FX_FACTION_A = 1;
const int FX_FACTION_B = 2;
string[3] fx_ownerUnit;
int[3] fx_ownerRole;
string[1] fx_removed;

string fx_Worker (int role) {
    if (role == FX_FACTION_A) { return "Drone"; }
    if (role == FX_FACTION_B) { return "SCV"; }
    return "Probe";
}

void fx_InitPermissions () {
    fx_ownerUnit[0] = "Drone"; fx_ownerRole[0] = FX_FACTION_A;
    fx_ownerUnit[1] = "Probe"; fx_ownerRole[1] = 3;
    fx_ownerUnit[2] = "Marine"; fx_ownerRole[2] = FX_FACTION_B;
    fx_removed[0] = "SiegeTank";
}

void fx_ApplyTech (int p) {
    int i; int role = fx_Role(p);
    for (i = 0; i < 3; i += 1) {
        if (fx_ownerRole[i] != role) { TechTreeUnitAllow(p, fx_ownerUnit[i], false); }
    }
    for (i = 0; i < 1; i += 1) { TechTreeUnitAllow(p, fx_removed[i], false); }
}
'''

LOGGING = r'''
int fx_snapCount = 0;
int fx_minuteCount = 0;

void fx_SaveSnapshot () {
    fx_snapCount += 1;
    BankValueSetFromInt(fx_bank, "Snapshots", "S" + IntToString(fx_snapCount), fx_snapCount);
}

bool fx_OnSnap (bool testConds, bool runActions) {
    if (!fx_started || fx_over) { return true; }
    fx_SaveSnapshot();
    return true;
}
'''

DEFENSE = r'''
void fx_AttackWave (int p) {
    unitgroup army = fx_Army(p);
    unitgroup threats = UnitGroup(null, 2, RegionCircle(fx_home, 18.0), UnitFilterStr("-;Dead,Hidden,Structure,Worker"));
    if (UnitGroupCount(threats, c_unitCountAlive) > 0) {
        UnitIssueOrder(fx_LocalDefender(p), OrderTargetingPoint(AbilityCommand("attack", 0), fx_home), c_orderQueueReplace);
    }
    fixed strength = fx_ArmySupply(army);
    if (strength < 12.0) { return; }
    UnitGroupIssueOrder(army, OrderTargetingPoint(AbilityCommand("attack", 0), fx_target), c_orderQueueReplace);
}
'''


def change(text, old, new):
    assert old in text, old[:80]
    return text.replace(old, new, 1)


SHARED_WORKER = change(change(PERMISSIONS, 'fx_ownerUnit[2] = "Marine";', 'fx_ownerUnit[2] = "Drone";'), 'if (role == FX_FACTION_B) { return "SCV"; }', 'if (role == FX_FACTION_B) { return "Drone"; }')

# name -> (check, severity expected or 'PASS', Galaxy source)
CASES = {
    'distinct faction units and workers': ('ai_unit_permissions', 'PASS', PERMISSIONS),
    'shared worker disabled for both factions': ('ai_unit_permissions', 'FAIL',
        SHARED_WORKER),
    'shared combat unit disabled': ('ai_unit_permissions', 'FAIL',
        change(change(PERMISSIONS, 'fx_ownerUnit[1] = "Probe";', 'fx_ownerUnit[1] = "Marine";'),
               'if (role == FX_FACTION_B) { return "SCV"; }', 'if (role == FX_FACTION_B) { return "Probe"; }')),
    'default faction worker disabled': ('ai_unit_permissions', 'FAIL',
        change(PERMISSIONS, 'fx_ownerUnit[0] = "Drone";', 'fx_ownerUnit[0] = "Probe";')),
    'worker in removal list': ('ai_unit_permissions', 'FAIL',
        change(PERMISSIONS, 'fx_removed[0] = "SiegeTank";', 'fx_removed[0] = "Drone";')),
    'unrolled shared unit conflict': ('ai_unit_permissions', 'FAIL', r'''
void fx_ApplyTech (int p, int role) {
    if (role != 1) { TechTreeUnitAllow(p, "Drone", false); }
    if (role != 2) { TechTreeUnitAllow(p, "Drone", false); }
}
'''),
    'correct shared permission rule': ('ai_unit_permissions', 'PASS',
        change(SHARED_WORKER,
               'if (fx_ownerRole[i] != role)', 'if (!fx_AnyOwner(fx_ownerUnit[i], role))')),
    'shared worker restored afterwards': ('ai_unit_permissions', 'PASS',
        change(SHARED_WORKER,
               'TechTreeUnitAllow(p, fx_removed[i], false); }',
               'TechTreeUnitAllow(p, fx_removed[i], false); } TechTreeUnitAllow(p, "Drone", true);')),
    'shared worker possibly restored': ('ai_unit_permissions', 'WARN',
        change(SHARED_WORKER,
               'TechTreeUnitAllow(p, fx_removed[i], false); }',
               'TechTreeUnitAllow(p, fx_removed[i], false); }\n    if (role == 1) { TechTreeUnitAllow(p, "Drone", true); }')),
    'permission entries outside the loop': ('ai_unit_permissions', 'PASS',
        change(change(change(PERMISSIONS, 'fx_ownerUnit[1] = "Probe";', 'fx_ownerUnit[1] = "Marine";'),
                          'if (role == FX_FACTION_B) { return "SCV"; }', 'if (role == FX_FACTION_B) { return "Probe"; }'), 'i < 3;', 'i < 2;')),
    'mission phases are not factions': ('ai_unit_permissions', 'PASS', r'''
void fx_Phase (int p, int phase) {
    if (phase != 1) { TechTreeUnitAllow(p, "Marine", false); }
    if (phase != 2) { TechTreeUnitAllow(p, "Marine", false); }
}
'''),
    'commented-out permission conflict': ('ai_unit_permissions', 'PASS',
        '// if (role != 1) { TechTreeUnitAllow(p, "Drone", false); }\n'
        '/* void fx_Old (int p, int role) { if (role != 1) { TechTreeUnitAllow(p, "Drone", false); } '
        'if (role != 2) { TechTreeUnitAllow(p, "Drone", false); } } */\n' + PERMISSIONS),

    'snapshots continue until game end': ('ai_logging', 'PASS', LOGGING),
    'snapshot counter stops logging': ('ai_logging', 'FAIL',
        change(LOGGING, 'if (!fx_started || fx_over)', 'if (!fx_started || fx_over || fx_snapCount >= 30)')),
    'minute counter limits snapshots': ('ai_logging', 'FAIL', LOGGING + r'''
void fx_SaveSummary () {
    if (fx_addMinute && fx_minuteCount < 30) {
        fx_minuteCount += 1;
        BankValueSetFromInt(fx_bank, "Minutes", IntToString(fx_minuteCount), 1);
    }
}
'''),
    'snapshot ring buffer': ('ai_logging', 'PASS',
        change(LOGGING, 'if (!fx_started || fx_over) { return true; }', 'if (fx_snapCount >= 30) { fx_snapCount = 0; }')),
    'snapshots thinned later in the game': ('ai_logging', 'PASS', r'''
void fx_Tick () {
    if (fx_minuteCount < 5) { fx_SaveSnapshot(); }
    else if (fx_minuteCount % 5 == 0) { fx_SaveSnapshot(); }
    BankSave(fx_bank);
}
'''),
    'capped low-value event buffer': ('ai_logging', 'PASS', r'''
void fx_LogEvent () {
    if (fx_logCount >= 80) { return; }
    BankValueSetFromString(fx_bank, "Events", IntToString(fx_logCount), "event");
}
'''),
    'gameplay phase ends after ten minutes': ('ai_logging', 'PASS', r'''
void fx_Spawn () {
    if (fx_minute >= 10) { return; }
    UnitCreate(1, "Marine", 0, 2, fx_home, 0.0);
    BankSave(fx_bank);
}
'''),
    'ambiguous minute limit only warns': ('ai_logging', 'WARN', r'''
void fx_Tick () {
    if (fx_minute < 10) { fx_LogProgress(); }
    BankSave(fx_bank);
}
'''),

    'filtered local defense and supply-based attacks': ('ai_defense_readiness', 'PASS', DEFENSE),
    'unfiltered defense exits the update': ('ai_defense_readiness', 'FAIL',
        change(change(DEFENSE, 'Dead,Hidden,Structure,Worker', 'Dead,Hidden'),
               'UnitIssueOrder(fx_LocalDefender(p), OrderTargetingPoint(AbilityCommand("attack", 0), fx_home), c_orderQueueReplace);',
               'UnitGroupIssueOrder(army, OrderTargetingPoint(AbilityCommand("attack", 0), fx_home), c_orderQueueReplace); return;')),
    'attack readiness by raw unit count': ('ai_defense_readiness', 'WARN',
        change(change(DEFENSE, 'fixed strength = fx_ArmySupply(army);', 'int cnt = UnitGroupCount(army, c_unitCountAlive);'),
               'if (strength < 12.0)', 'if (cnt < 8)')),
    'inline unit count starts an attack': ('ai_defense_readiness', 'WARN', r'''
void fx_Attack (int p) {
    if (UnitGroupCount(army, c_unitCountAlive) >= 8) {
        UnitGroupIssueOrder(army, OrderTargetingPoint(AbilityCommand("attack", 0), fx_target), c_orderQueueReplace);
    }
}
'''),
    'unfiltered defense continues the update': ('ai_defense_readiness', 'PASS',
        change(DEFENSE, 'Dead,Hidden,Structure,Worker', 'Dead,Hidden')),
    'defense removes harmless units before deciding': ('ai_defense_readiness', 'PASS', r"""
void fx_Defend (int p) {
    unitgroup threats = UnitGroup(null, 2, RegionCircle(fx_home, 18.0), UnitFilterStr("-;Dead"));
    fx_FilterHarmless(threats);
    if (UnitGroupCount(threats, c_unitCountAlive) > 0) {
        UnitGroupIssueOrder(army, OrderTargetingPoint(AbilityCommand("attack", 0), fx_home), c_orderQueueReplace);
        return;
    }
}
"""),
    'defense with only a conditional return': ('ai_defense_readiness', 'PASS', r"""
void fx_Defend (int p) {
    unitgroup threats = UnitGroup(null, 2, RegionCircle(fx_home, 18.0), UnitFilterStr("-;Dead"));
    if (UnitGroupCount(threats, c_unitCountAlive) > 0) {
        UnitGroupIssueOrder(army, OrderTargetingPoint(AbilityCommand("attack", 0), fx_home), c_orderQueueReplace);
        if (fx_over) { return; }
    }
}
"""),
    'defense evaluates threats through a helper': ('ai_defense_readiness', 'PASS', r'''
void fx_Defend (int p) {
    unitgroup threats = UnitGroup(null, 2, RegionCircle(fx_home, 18.0), UnitFilterStr("-;Dead"));
    if (fx_CountRealThreats(threats) > 0) {
        UnitGroupIssueOrder(fx_LocalArmy(p), OrderTargetingPoint(AbilityCommand("attack", 0), fx_home), c_orderQueueReplace);
        return;
    }
}
'''),
    'minimum army size combined with supply': ('ai_defense_readiness', 'PASS',
        change(DEFENSE, 'if (strength < 12.0)', 'int cnt = UnitGroupCount(army, c_unitCountAlive);\n    if (strength < 12.0 || cnt < 3)')),
    'detector count does not decide attack readiness': ('ai_defense_readiness', 'PASS', r'''
void fx_Attack (int p) {
    int detectors = UnitGroupCount(fx_detectors, c_unitCountAlive);
    if (detectors >= 2) { return; }
    UnitGroupIssueOrder(army, OrderTargetingPoint(AbilityCommand("attack", 0), fx_target), c_orderQueueReplace);
}
'''),
}

for _n in ('ai_unit_permissions', 'ai_logging', 'ai_defense_readiness'):
    CASES['empty script for ' + _n] = (_n, 'PASS', '')

MUTATION_CASES = [
    ('shared worker disabled for both factions', ''),
    ('worker in removal list', ''),
    ('snapshot counter stops logging', ''),
    ('minute counter limits snapshots', ''),
    ('unfiltered defense exits the update', ''),
    ('attack readiness by raw unit count', 'WARN: '),
]


def mutations(c, sub, rewrite):
    path = os.path.join(c, 'MapScript.galaxy')
    out = {}
    for name, prefix in MUTATION_CASES:
        chk, _, source = CASES[name]
        out[prefix + 'AI: ' + name] = (chk, lambda source=source: rewrite(path, lambda t: t + '\n' + source))
    out.update(__import__('selftest_ai_lessons').mutations(c, rewrite))
    out.update(__import__('selftest_ai_expansion').mutations(c, rewrite))
    out.update(__import__('selftest_ai_research').mutations(c, rewrite))
    return out


def status_matches(rows, expected):
    states = [s for s, _ in rows]
    if expected == 'PASS': return bool(states) and all(s == 'PASS' for s in states)
    if expected == 'WARN': return 'WARN' in states and 'FAIL' not in states
    return 'FAIL' in states


def run_tests(ok):
    __import__('selftest_ai_lessons').run_tests(ok)
    __import__('selftest_ai_expansion').run_tests(ok)
    __import__('selftest_ai_research').run_tests(ok)
    import checks as K
    for name, (chk, expected, source) in CASES.items():
        ctx = types.SimpleNamespace(files={'MapScript.galaxy': source.encode('utf-8')}, script=source, manifest={})
        try:
            rows = K.REGISTRY[chk]['fn'](ctx)
            good = status_matches(rows, expected)
        except Exception as e:
            rows = repr(e); good = False
        ok(good, 'AI check %s: %s -> %s%s' % (chk, name, expected, '' if good else ' (got %s)' % (rows,)))

    import xml.etree.ElementTree as ET
    bad = CASES['shared worker disabled for both factions'][2]
    root = ET.Element('TriggerData')
    ET.SubElement(root, 'ScriptCode').text = bad
    triggers = ET.tostring(root)
    separate = types.SimpleNamespace(files={'MapScript.galaxy': b'void InitMap () {}',
                                            'TriggerLibs/FixtureAI.galaxy': bad.encode('utf-8')}, script='', manifest={})
    editor = types.SimpleNamespace(files={'MapScript.galaxy': b'', 'Triggers': triggers}, script='', manifest={})
    for label, ctx in (('separately packed Galaxy file', separate), ('editor trigger code', editor)):
        rows = K.REGISTRY['ai_unit_permissions']['fn'](ctx)
        ok(status_matches(rows, 'FAIL'), 'AI check ai_unit_permissions reads %s' % label)


if __name__ == '__main__':
    import checks  # noqa: F401
    failed = []
    def report(cond, msg):
        print(('PASS ' if cond else 'FAIL ') + msg)
        if not cond: failed.append(msg)
    run_tests(report)
    print('selftest_ai: %d FAIL' % len(failed))
    sys.exit(1 if failed else 0)
