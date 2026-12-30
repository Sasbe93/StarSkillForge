"""Regression fixtures for custom AI research (weapon, armor and unit upgrades)."""
import os, sys, tempfile, types

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
for _p in ('tools', os.path.join('tools', 'checks'), os.path.join('tools', 'lib')):
    if os.path.join(ROOT, _p) not in sys.path: sys.path.insert(0, os.path.join(ROOT, _p))

BANK = r'''
bank fx_bank;
void fx_Log (string tag, string detail) {
    BankValueSetFromString(fx_bank, "Events", tag, detail);
}
'''

GOOD = BANK + r'''
const int fx_cN = 9;
string[9] fx_upgrade;
int[9] fx_cmd;
string[9] fx_ability;
void fx_AIInit () {
    fx_ability[0] = "evolutionchamberresearch"; fx_upgrade[0] = "ZergMeleeWeaponsLevel1"; fx_cmd[0] = 0;
    fx_ability[1] = "evolutionchamberresearch"; fx_upgrade[1] = "ZergMeleeWeaponsLevel2"; fx_cmd[1] = 1;
    fx_ability[2] = "evolutionchamberresearch"; fx_upgrade[2] = "ZergMeleeWeaponsLevel3"; fx_cmd[2] = 2;
    fx_ability[3] = "evolutionchamberresearch"; fx_upgrade[3] = "ZergGroundArmorsLevel1"; fx_cmd[3] = 3;
    fx_ability[4] = "evolutionchamberresearch"; fx_upgrade[4] = "ZergGroundArmorsLevel2"; fx_cmd[4] = 4;
    fx_ability[5] = "evolutionchamberresearch"; fx_upgrade[5] = "ZergGroundArmorsLevel3"; fx_cmd[5] = 5;
    fx_ability[6] = "SpawningPoolResearch"; fx_upgrade[6] = "zerglingmovementspeed"; fx_cmd[6] = 1;
    fx_ability[7] = "SpawningPoolResearch"; fx_upgrade[7] = "zerglingattackspeed"; fx_cmd[7] = 0;
    fx_ability[8] = "LairResearch"; fx_upgrade[8] = "Burrow"; fx_cmd[8] = 3;
}
void fx_AIResearch (int p) {
    unitgroup g; unit b; int i; int j;
    for (i = 0; i < fx_cN; i += 1) {
        if (TechTreeUpgradeCount(p, fx_upgrade[i], c_techCountCompleteOnly) > 0) {
            fx_Log("AI_RESEARCH_DONE", fx_upgrade[i]);
            continue;
        }
        if (fx_ability[i] == "SpawningPoolResearch") {
            g = UnitGroup("SpawningPool", p, RegionEntireMap(), UnitFilterStr("-;UnderConstruction,Dead"), 0);
        }
        else {
            g = UnitGroup("EvolutionChamber", p, RegionEntireMap(), UnitFilterStr("-;UnderConstruction,Dead"), 0);
        }
        for (j = 1; j <= UnitGroupCount(g, c_unitCountAlive); j += 1) {
            b = UnitGroupUnit(g, j);
            if (UnitOrderCount(b) == 0) {
                if (!UnitIssueOrder(b, Order(AbilityCommand(fx_ability[i], fx_cmd[i])), c_orderQueueReplace)) {
                    fx_Log("AI_RESEARCH_FAIL", "reason=research order rejected");
                }
            }
        }
    }
}
void fx_Train (int p, int cmd) {
    UnitIssueOrder(fx_larva, Order(AbilityCommand("LarvaTrain", cmd)), c_orderQueueReplace);
}
void fx_AIStep (int p) {
    fx_AIInit();
    fx_Train(p, 1);
    fx_AIResearch(p);
}
'''

NONE = BANK + r'''
void fx_AIStep (int p) {
    UnitIssueOrder(fx_larva, Order(AbilityCommand("LarvaTrain", 1)), c_orderQueueReplace);
}
'''

HUMAN = r'''
void fx_EventOrder (int p) {
    UnitIssueOrder(fx_larva, Order(AbilityCommand("LarvaTrain", 1)), c_orderQueueReplace);
}
'''

FIXED = GOOD + r'''
void fx_AIExtraResearch (int p) {
    unitgroup g = UnitGroup("EvolutionChamber", p, RegionEntireMap(), UnitFilterStr("-;UnderConstruction,Dead"), 0);
    unit b = UnitGroupUnit(g, 1);
    UnitIssueOrder(b, Order(AbilityCommand("evolutionchamberresearch", 0)), c_orderQueueReplace);
    fx_Log("AI_RESEARCH_DONE", "research");
    fx_Log("AI_RESEARCH_FAIL", "reason=rejected");
}
'''

CUSTOM = {
 'Base.SC2Data\\GameData\\AbilData.xml': b'<Catalog><CAbilResearch id="FX_CustomResearch"><InfoArray index="Research1" Upgrade="FX_CustomSpeed"/></CAbilResearch><CAbilTrain id="FX_Train"><InfoArray index="Train1"><Unit value="FX_Soldier"/></InfoArray></CAbilTrain></Catalog>',
 'Base.SC2Data\\GameData\\UpgradeData.xml': b'<Catalog><CUpgrade id="FX_CustomSpeed"><AffectedUnitArray value="FX_Soldier"/></CUpgrade></Catalog>',
 'Base.SC2Data\\GameData\\UnitData.xml': b'<Catalog><CUnit id="FX_Soldier"/><CUnit id="FX_Lab"><AbilArray Link="FX_CustomResearch"/></CUnit></Catalog>',
}
CUSTOM_NONE = r'''
void fx_AIStep (int p) {
    UnitIssueOrder(fx_b, Order(AbilityCommand("FX_Train", 0)), c_orderQueueReplace);
}
'''
CUSTOM_GOOD = BANK + r'''
void fx_AIStep (int p) {
    unitgroup g; int i; unit b;
    UnitCreate(1, "FX_Soldier", 0, p, fx_home, 0.0);
    if (TechTreeUpgradeCount(p, "FX_CustomSpeed", c_techCountCompleteOnly) == 0) {
        g = UnitGroup("FX_Lab", p, RegionEntireMap(), UnitFilterStr("-;UnderConstruction,Dead"), 0);
        for (i = 1; i <= UnitGroupCount(g, c_unitCountAlive); i += 1) {
            b = UnitGroupUnit(g, i);
            if (UnitIssueOrder(b, Order(AbilityCommand("FX_CustomResearch", 0)), c_orderQueueReplace)) {
                fx_Log("AI_RESEARCH_START", "custom research started");
            }
            else { fx_Log("AI_RESEARCH_FAIL", "reason=rejected"); }
        }
    }
}
'''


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
    no_log = GOOD.replace('fx_Log("AI_RESEARCH_DONE", fx_upgrade[i]);', '').replace(
        'fx_Log("AI_RESEARCH_FAIL", "reason=research order rejected");', '')
    first_only = GOOD.replace('UnitFilterStr("-;UnderConstruction,Dead"), 0', 'UnitFilterStr("-;UnderConstruction,Dead"), 1')
    missing_armor = '\n'.join(l for l in GOOD.split('\n') if 'ZergGroundArmors' not in l)
    missing_unit = '\n'.join(l for l in GOOD.split('\n') if 'zerglingattackspeed' not in l)
    missing_higher = '\n'.join(l for l in GOOD.split('\n') if 'ZergMeleeWeaponsLevel2' not in l and 'ZergMeleeWeaponsLevel3' not in l)
    return [
        ('table-driven research covers the army', 'PASS', GOOD, None, None, ''),
        ('AI produces units and never researches', 'FAIL', NONE, None, None, 'never researches ZergMeleeWeapons'),
        ('AI skips armor research', 'FAIL', missing_armor, None, None, 'never researches ZergGroundArmors'),
        ('partial unit upgrade coverage', 'WARN', missing_unit, None, None, 'zerglingattackspeed'),
        ('only the first level of a multi-level line', 'FAIL', missing_higher, None, None, 'only ZergMeleeWeaponsLevel1'),
        ('fixed level 1 without a level check', 'FAIL', FIXED, None, None, 'without checking the current upgrade level'),
        ('research outcomes not logged', 'FAIL', no_log, None, None, 'not logged'),
        ('only the first research building', 'FAIL', first_only, None, None, 'only the first research building'),
        ('human-only script is not AI', 'PASS', HUMAN, None, None, ''),
        ('documented exception', 'PASS', NONE, None, 'AI_RESEARCH_OK: all :: scripted mission with no research', 'accepted'),
        ('custom unit upgrade never researched', 'FAIL', CUSTOM_NONE, CUSTOM, None, 'never researches its unit upgrade FX_CustomSpeed'),
        ('custom unit upgrade researched', 'PASS', CUSTOM_GOOD, CUSTOM, None, ''),
        ('commented-out AI research does not count', 'PASS', '/*\n' + NONE + '\n*/\nvoid InitMap () {}', None, None, ''),
    ]


def run_tests(ok):
    import checks as K
    for name, expected, src, extra, notes, contains in cases():
        with tempfile.TemporaryDirectory() as tmp:
            if notes is not None:
                folder = os.path.join(tmp, 'map'); os.mkdir(folder)
                with open(os.path.join(folder, 'Design_Note.md'), 'w', encoding='utf-8') as fh: fh.write(notes)
            else:
                folder = tmp
            try:
                rows = K.REGISTRY['ai_research']['fn'](context(src, extra, folder))
                got = state(rows)
                good = got == expected and (not contains or any(contains in m for _, m in rows))
            except Exception as ex:
                rows = repr(ex); good = False
            ok(good, 'AI research check: %s -> %s%s' % (name, expected, '' if good else ' (got %s)' % (rows,)))


def mutations(c, rewrite):
    path = os.path.join(c, 'MapScript.galaxy')
    def add(source):
        def run():
            rewrite(path, lambda t: t + '\n' + source)
        return run
    return {'AI: produces units without researching upgrades': ('ai_research', add(NONE))}


if __name__ == '__main__':
    import checks  # noqa: F401
    failed = []
    def report(cond, msg):
        print(('PASS ' if cond else 'FAIL ') + msg)
        if not cond: failed.append(msg)
    run_tests(report)
    print('selftest_ai_research: %d failed' % len(failed))
    sys.exit(1 if failed else 0)
