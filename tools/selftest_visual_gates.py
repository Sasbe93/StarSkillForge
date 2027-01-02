#!/usr/bin/env python3
"""Saved-map fixtures for visual impassable terrain, chambers, ability gates, MainRun and creep removal."""
import contextlib
import io
import os
import shutil
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, 'checks'), os.path.join(HERE, 'lib'), HERE]
import numpy as np
import checks as K
import checks_visual_gates as V
from sc2forge.mission import MapProject
from sc2forge import analysis as A
import measure_liquid as ML

TMP = tempfile.mkdtemp(prefix='visual_gates_')
FAILS = []


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    mode = 'wb' if isinstance(data, bytes) else 'w'
    with open(path, mode, **({} if isinstance(data, bytes) else {'encoding': 'utf8'})) as f:
        f.write(data)


def setup():
    m = MapProject('Fixture', 64, 64, tileset='VolcanoIsle', kind='mission', seed=7)
    m.player(1, 'Terr', 'Player', start=(12.5, 12.5))
    m.computer(2, 'Zerg', 'Enemy', start=(50.5, 50.5))
    with contextlib.redirect_stdout(io.StringIO()):
        m.build(os.path.join(TMP, 'base', 'Fixture.SC2Map'), write_components=True, tts=False)
    return os.path.join(TMP, 'base', 'Fixture_components')


BASE = setup()
CASE = os.path.join(TMP, 'case')


def doodad(t, x, y, i):
    return '<ObjectDoodad Id="%d" Position="%g,%g,0" Type="%s" Scale="1,1,1"/>' % (i, x, y, t)


def unit(t, x, y, i):
    return '<ObjectUnit Id="%d" Position="%g,%g,0" UnitType="%s" Player="0"/>' % (i, x, y, t)


def make(brief='', objects=(), script='', paint=(), data='', region=None, water=False, test=None):
    shutil.rmtree(CASE, ignore_errors=True)
    os.makedirs(CASE)
    path = os.path.join(CASE, 'Fixture.SC2Map')
    shutil.copytree(BASE, path)
    op = os.path.join(path, 'Objects')
    with open(op, encoding='utf8') as f:
        o = f.read()
    write(op, o.replace('</PlacedObjects>', ''.join(objects) + '</PlacedObjects>'))
    write(os.path.join(CASE, 'Design_Brief.md'), brief + '\n')
    write(os.path.join(path, 'MapScript.galaxy'), script)
    if paint:
        g = np.zeros((64, 64), np.uint8)
        for x0, y0, x1, y1 in paint:
            g[y0:y1, x0:x1] = 255
        write(os.path.join(path, 'CellAttribute_Pnp'), struct.pack('<I', 64 * 64 * 8) + g.tobytes())
    if data:
        write(os.path.join(path, 'Base.SC2Data', 'GameData', 'UnitData.xml'), '<Catalog>' + data + '</Catalog>')
    if region:
        name, (x0, y0, x1, y1) = region
        write(os.path.join(path, 'Regions'), '<Regions><region id="1"><name value="%s"/><shape type="rect"><quad value="%g,%g,%g,%g"/></shape></region></Regions>'
              % (name, x0, y0, x1, y1))
    if water:
        wid = water
        rec = wid.encode('ascii').ljust(16, b'\0') + b'\0' * 24 + struct.pack('<4f', 24, 24, 40, 40)
        write(os.path.join(path, 't3Water'), b'WATR' + struct.pack('<II', 100, 1) + b'\0' * 20 + rec)
        c = K.Ctx(path)
        _, h = c.map.heightmap()
        write(os.path.join(path, 'Base.SC2Data', 'GameData', 'WaterData.xml'),
              '<Catalog><CWater id="%s"><State index="0"><Height value="%g"/></State></CWater></Catalog>'
              % (wid, float(h[32, 32]) + (2.0 if water == 'DeepFixture' else 0.2)))
    if test is not None:
        tp = os.path.join(CASE, 'Test.SC2Map')
        os.makedirs(tp)
        write(os.path.join(tp, 'MapScript.galaxy'), test)
    return K.Ctx(path)


def run(label, fn, bad=None, count=None, **kw):
    try:
        c = make(**kw)
        registered = K.REGISTRY[fn]['fn']
        res = registered(c)
        fails = [m for s, m in res if s == 'FAIL']
    except Exception as e:
        import traceback
        traceback.print_exc()
        fails = ['CRASH %r' % e]
        bad = '__never__'
    if bad is None:
        good = not fails
    else:
        good = bool(fails) and all(bad in x for x in fails) and (count is None or len(fails) == count)
    print(('ok   ' if good else 'FAIL ') + label)
    if not good:
        print('     ', fails)
        FAILS.append(label)


def mainrun(body='', pre=''):
    return pre + '\nbool vsf_MainRun (bool testConds, bool runActions) {\n' + body + '\nBankValueSetFromString(b, "MainRun", "summary", "MAINRUN PASS");\nreturn true;\n}\n'


def main():
    area = [(28, 28, 34, 34)]
    run('flat invisible blocker fails', 'visual_impassable', 'flat walkable-looking', count=1, paint=area)
    run('narrow invisible wall fails', 'visual_impassable', 'flat walkable-looking', count=1, paint=[(20, 30, 40, 31)])
    rocks = [doodad('RockGiant', x + 0.5, y + 0.5, 100 + n)
             for n, (x, y) in enumerate((x, y) for x in range(28, 35, 2) for y in range(28, 35, 2))]
    run('rocks covering blocked area pass', 'visual_impassable', paint=area, objects=rocks)
    run('small plants do not explain blocker', 'visual_impassable', 'flat walkable-looking', count=1,
        paint=area, objects=[doodad('RockSmall', 30, 30, 100)])
    run('deep water explains blocker', 'visual_impassable', paint=area, water='DeepFixture')
    run('shallow water does not explain blocker', 'visual_impassable', 'flat walkable-looking', count=1, paint=area, water='ShallowFixture')

    # Turn part of the saved terrain into low ground and paint beside it.
    c = make()
    path = os.path.join(c.path, 't3HeightMap')
    with open(path, 'rb') as f:
        raw = bytearray(f.read())
    _, _, sx, sy = struct.unpack_from('<4sIII', raw, 0)
    arr = np.frombuffer(raw, dtype='<u2', count=sx * sy * 3, offset=32).reshape(sy, sx, 3)
    arr[28:35, 24:28, 2] = 0
    write(path, bytes(raw))
    g = np.zeros((64, 64), np.uint8)
    g[29:33, 28:30] = 255
    write(os.path.join(c.path, 'CellAttribute_Pnp'), struct.pack('<I', 64 * 64 * 8) + g.tobytes())
    res = V.visual_impassable(K.Ctx(c.path))
    good = not any(s == 'FAIL' for s, _ in res)
    print(('ok   ' if good else 'FAIL ') + 'cliff-lip belt passes')
    if not good:
        print(res); FAILS.append('cliff belt')

    chamber = 'CHAMBER: Moss Landing :: 24,24,38,38 :: ruins and waymarks around the landing'
    group = [doodad('CharBones', 29, 29, 201), doodad('CharRock', 31, 29, 202), doodad('CharWeed', 30, 31, 203)]
    run('composed named chamber passes', 'composed_chambers', brief=chamber, objects=group)
    run('empty chamber fails', 'composed_chambers', 'compose a group', count=1, brief=chamber)
    scatter = [doodad('CharBones', 24, 24, 201), doodad('CharRock', 37, 24, 202), doodad('CharWeed', 24, 37, 203)]
    run('scattered chamber fails', 'composed_chambers', 'no grouped', count=1, brief=chamber, objects=scatter)
    run('unnamed chamber region fails', 'composed_chambers', 'descriptive name', count=1, region=('Chamber 1', (24, 24, 38, 38)), objects=group)

    gate = 'ABILITY_GATE: Sunken Arch :: 28,28,36,36 :: Burn :: protected :: the arch sinks into the ruins when burned'
    destroy = gate.replace(':: protected ::', ':: destruction ::')
    rock = [unit('DestructibleRock4x4', 32, 32, 301)]
    protected = '<CUnit id="ProtectedGate"><FlagArray index="Invulnerable" value="1"/><FlagArray index="Untargetable" value="1"/><FlagArray index="Unselectable" value="1"/></CUnit>'
    inherited = protected + '<CUnit id="ProtectedGateChild" parent="ProtectedGate"/>'
    run('destructible unit sealing gate fails', 'gate_blockers', 'without Invulnerable, Untargetable, Unselectable', count=1, brief=gate, objects=rock)
    run('destructible doodad sealing gate fails', 'gate_blockers', 'destructible doodad', count=1, brief=gate,
        objects=[doodad('DestructibleRockDoodad4x4', 32, 32, 302)])
    run('intended destruction passes', 'gate_blockers', brief=destroy, objects=rock)
    run('protected custom blocker passes', 'gate_blockers', brief=gate, objects=[unit('ProtectedGateChild', 32, 32, 301)], data=inherited)
    partial = protected.replace('<FlagArray index="Untargetable" value="1"/>', '')
    run('targetable blocker fails', 'gate_blockers', 'without Untargetable;', count=1,
        brief=gate, objects=[unit('ProtectedGate', 32, 32, 301)], data=partial)
    script = ('void Setup () {\nunit g = UnitFromId(301);\nUnitSetState(g, c_unitStateInvulnerable, true);\n'
              'UnitSetState(g, c_unitStateTargetable, false);\nUnitSetState(g, c_unitStateSelectable, false);\n}\n')
    run('script-protected blocker passes', 'gate_blockers', brief=gate, objects=rock, script=script)
    run('invisible blocker needs scenery', 'gate_blockers', 'invisible blocker', count=1, brief=gate,
        objects=[unit('PathingBlocker', 32, 32, 301)])
    run('invisible blocker integrated into scenery passes', 'gate_blockers', brief=gate,
        objects=[unit('PathingBlocker', 32, 32, 301), doodad('RockGiant', 32, 32, 302)])
    run('terrain gate passes', 'gate_blockers', brief=gate)
    run('undeclared named ability gate is checked', 'gate_blockers', 'without Invulnerable', count=1,
        region=('Ability Gate North', (28, 28, 36, 36)), objects=rock)

    def objective(title, primary='true'):
        return 'void Goals () {\no = ObjectiveCreate(StringToText("%s"), StringToText("Details"), c_objectiveStateActive, %s);\n}\n' % (title, primary)
    run('mission outcome main objective passes', 'ability_objectives', brief=gate, script=objective('Destroy the brood hive'))
    run('ability gate as main objective fails', 'ability_objectives', 'makes an ability obstacle', count=1, brief=gate, script=objective('Open Sunken Arch'))
    run('generic barrier main objective fails', 'ability_objectives', 'makes an ability obstacle', count=1, script=objective('Burn the barrier'))
    run('secondary gate objective passes', 'ability_objectives', brief=gate, script=objective('Open Sunken Arch', 'false'))
    promoted = objective('Open Sunken Arch', 'false').replace('\n}\n', '\nObjectiveSetPrimary(o, true);\n}\n')
    run('promoted gate objective fails', 'ability_objectives', 'makes an ability obstacle', count=1, brief=gate, script=promoted)
    run('core ability objective passes', 'ability_objectives',
        brief=gate + '\nABILITY_CORE: Burn :: burning the old seals is the central mechanic of this mission',
        script=objective('Open Sunken Arch'))

    wait = 'void Helper () {\nwhile (UnitGroupCount(g, c_unitCountAlive) > 0) {\nWait(0.5, c_timeGame);\n}\n}\n'
    second = wait + 'void Stage () {\nHelper();\n}\n'
    bounded = ('void Helper () {\nint n; n = 0;\nwhile (UnitGroupCount(g, c_unitCountAlive) > 0 && n < 20) {\n'
               'Wait(0.5, c_timeGame);\nn += 1;\n}\n}\n')
    run('nonblocking wave stage passes', 'mainrun_blocking_helpers',
        script=mainrun('UnitCreate(2, "Zergling", c_unitCreateIgnorePlacement, 3, Point(30,30), 0);\nUnitIssueOrder(...);'))
    run('direct unbounded wave wait fails', 'mainrun_blocking_helpers', 'without a time limit', count=1,
        script=mainrun('while (UnitIsAlive(u)) { Wait(0.5, c_timeGame); }'))
    run('nested helper unbounded wait fails', 'mainrun_blocking_helpers', 'Helper waits without a time limit', count=1,
        script=mainrun('Stage();', second))
    run('bounded helper passes', 'mainrun_blocking_helpers', script=mainrun('Helper();', bounded))
    run('break timeout passes', 'mainrun_blocking_helpers',
        script=mainrun('Helper();', wait.replace('Wait(0.5, c_timeGame);', 'Wait(0.5, c_timeGame);\nif (GameGetMissionTime() > deadline) { break; }')))
    async_script = ('trigger bg;\nbool Background (bool a, bool b) {\nwhile (UnitIsAlive(u)) { Wait(0.5, c_timeGame); }\nreturn true;\n}\nvoid StartBackground () {\nbg = TriggerCreate("Background");\nTriggerExecute(bg, true, false);\n}\n')
    run('asynchronous background helper passes', 'mainrun_blocking_helpers',
        script=mainrun('StartBackground();', async_script))
    run('synchronous background trigger fails', 'mainrun_blocking_helpers', 'Background waits without a time limit', count=1,
        script=mainrun('StartBackground();', async_script.replace('TriggerExecute(bg, true, false)', 'TriggerExecute(bg, true, true)')))

    early = mainrun('if (!ready) { return false; }')
    run('early return before summary fails', 'mainrun_blocking_helpers', 'before its final summary', count=1, script=early)
    run('missing summary fails', 'mainrun_blocking_helpers', 'no final summary', count=1,
        script=mainrun().replace('"summary"', '"other"'))
    run('stage dialog below counters passes', 'mainrun_blocking_helpers',
        script='int vsf_mainDialog = DialogCreate(1100, 120, c_anchorTop, 0, 150, false);\n' + mainrun())
    run('helper dialog over counters fails', 'mainrun_blocking_helpers', 'overlaps the mission counter', count=1,
        script=mainrun('Show();', 'void Show () {\nint d = DialogCreate(600, 100, c_anchorTop, 0, 20, false);\n}\n'))
    run('wide stage dialog fails', 'mainrun_blocking_helpers', 'outside the screen', count=1,
        script=mainrun('int d = DialogCreate(1200, 100, c_anchorTopRight, 900, 150, false);'))
    run('separate test map is inspected', 'mainrun_blocking_helpers', 'Helper waits', count=1,
        brief='MISSION_TEST_RUN: Test.SC2Map :: automated run', test=mainrun('Helper();', wait))

    both = ('void BurnCreep () {\nCreepModify(Point(30,30), 4.0, false, false);\n'
            'CreepModify(Point(30,30), 4.0, false, true);\n}\n')
    test = mainrun('BurnCreep();\nvsf_MainLog("creep", !CreepIsPresent(Point(30,30)), "creep removed");')
    brief = 'MISSION_TEST_RUN: Test.SC2Map :: automated run'
    run('both creep removals and assertion pass', 'creep_removal', brief=brief, script=both, test=both + test)
    only = both.replace('CreepModify(Point(30,30), 4.0, false, true);', '')
    run('permanent creep left behind fails', 'creep_removal', 'does not remove permanent creep', count=1, brief=brief, script=only, test=both + test)
    only2 = both.replace('CreepModify(Point(30,30), 4.0, false, false);', '')
    run('normal creep left behind fails', 'creep_removal', 'does not remove normal creep', count=1, brief=brief, script=only2, test=both + test)
    run('missing creep assertion fails', 'creep_removal', 'no test asserting', count=1, brief=brief, script=both, test=both + mainrun('BurnCreep();'))
    run('adding creep needs no removal test', 'creep_removal',
        script='void AddCreep () {\nCreepModify(Point(30,30), 4.0, true, true);\n}\n')
    equality = mainrun('BurnCreep();\nok = CreepIsPresent(Point(30,30)) == false;')
    run('explicit false creep assertion passes', 'creep_removal', brief=brief, script=both, test=both + equality)

    key = 'Base.SC2Data\\TriggerLibs\\Fixture.galaxy'
    for label, source, want in [
        ('standalone mod removes both creep types', both, ['PASS']),
        ('standalone mod leaving permanent creep fails', only, ['FAIL']),
        ('standalone mod without creep removal needs no finding', 'void Other () {}', []),
    ]:
        got = V.mod_creep_findings({key: source.encode()})
        good = [status for status, _ in got] == want
        print(('ok   ' if good else 'FAIL ') + label)
        if not good:
            print('     ', got)
            FAILS.append(label)


if __name__ == '__main__':
    try:
        main()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print('SELFTEST', 'FAIL' if FAILS else 'PASS', len(FAILS))
    sys.exit(1 if FAILS else 0)
