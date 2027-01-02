#!/usr/bin/env python3
"""Selftest for story opening, objective guard, preplaced enemy bases and mission test run checks."""
import os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, 'checks')); sys.path.insert(0, os.path.join(HERE, 'lib'))
import checks_mission_opening as M
import checks as K
sys.path.insert(0, HERE)
import deliver as D
import zipfile

class Ctx:
    def __init__(self, script='', units=(), brief=None, source='custom', body='A chapter place with a clear conflict and mood.', doodads=()):
        self.script = script; self.units = list(units); self.doodads = list(doodads); self._brief = brief or {}; self.dir = tempfile.mkdtemp()
        self.kind = 'mission'
        self.manifest = {'loading_screen': {'source': source},
                         'players': [{'id': 1, 'control': 'user'}, {'id': 2, 'control': 'computer'}]}
        self.files = {r'enUS.SC2Data\LocalizedData\GameStrings.txt': ('LoadingScreen/TextBody=' + body).encode()}
    def brief(self): return self._brief

def fails(fn, ctx): return [m for s, m in fn(ctx) if s == 'FAIL']
GOOD_SCRIPT = '''
void vsf_MissionInit () {
    CinematicFade(false, 0.0, c_fadeStyleNormal, ColorWithAlpha(0.0, 0.0, 0.0, 0.0), 0.0, true);
    vsf_DifficultyDialog();
}
void vsf_MissionStart () {
    vsf_PlayCinematic_intro();
}
bool vsf_Cine_intro (bool testConds, bool runActions) {
    TriggerSkippableBegin(PlayerGroupAll(), 0, null, true, false);
    vsf_SayCine("L1");
    Wait(0.50, c_timeReal);
    return true;
}
void vsf_SayFrom (string a, string b, text c, text d, fixed duration, bool cine) {
    Wait(duration + 0.5, c_timeReal);
    TransmissionClearAll();
    vsf_HidePortraits();
}
bool vsf_Check (bool testConds, bool runActions) {
    if (vsf_objArmed && vsf_targetsKilled >= 3) {
        GameOver(1, c_gameOverVictory, true, true);
    }
    return true;
}
'''
BAD_SCRIPT = GOOD_SCRIPT.replace('CinematicFade(false, 0.0, c_fadeStyleNormal, ColorWithAlpha(0.0, 0.0, 0.0, 0.0), 0.0, true);\n    ', '') \
    .replace('Wait(0.50, c_timeReal)', 'Wait(9.00, c_timeGame)') \
    .replace('vsf_objArmed && vsf_targetsKilled >= 3', 'vsf_targetsLeft == 0')

def unit(t, x, y, p=2): return dict(type=t, x=x, y=y, player=str(p))
good_units = [unit('Hatchery', 20, 20)] + [unit('Drone', 18 + i, 18) for i in range(6)] + \
    [unit(t, 24 + i * 2, 24) for i, t in enumerate(('SpawningPool', 'RoachWarren', 'SpineCrawler'))] + \
    [unit(t, 16 + i * 2, 26) for i, t in enumerate(('Zergling', 'Zergling', 'Roach', 'Queen'))]
bad_units = [unit('Hatchery', 20, 20)] + [unit('Drone', 18 + i, 18) for i in range(6)]

def main():
    cases = [
        ('story good', not fails(M.story_opening, Ctx(GOOD_SCRIPT))),
        ('story bad ranked/no black/stall', len(fails(M.story_opening, Ctx(BAD_SCRIPT, source='minimap', body='short'))) >= 3),
        ('guard good', not fails(M.objective_guard, Ctx(GOOD_SCRIPT))),
        ('guard bad empty count', len(fails(M.objective_guard, Ctx(BAD_SCRIPT))) == 1),
        ('enemy base good', not fails(M.enemy_bases_preplaced, Ctx(units=good_units))),
        ('enemy base bad lone hall', len(fails(M.enemy_bases_preplaced, Ctx(units=bad_units))) == 1),
    ]
    mush = [dict(type='Type%02d' % (i % 11)) for i in range(300)]
    places = [dict(type='Type%02d' % (i % 32)) for i in range(320)]
    brief_places = {'LOADING_ART': 'generated chapter art with characters and objective', 'PLACES': 'east shore; landing corridor; north nest; centre shrine; west basin; south ford'}
    cases.append(('place mush few types', len(fails(M.place_readability, Ctx(doodads=mush, brief=brief_places))) >= 1))
    cases.append(('place readable many types', not fails(M.place_readability, Ctx(doodads=places, brief=brief_places))))
    pile = [dict(type='Type%02d' % (i % 36)) for i in range(900)]
    cases.append(('place pile density many types', any('pile density' in m for m in fails(M.place_readability, Ctx(doodads=pile, brief=brief_places)))))
    rich_outside = [dict(type='Type%02d' % (i % 36), x=50.0, y=50.0) for i in range(500)] + [dict(type='Type%02d' % (i % 36), x=2.0, y=2.0) for i in range(300)]
    ctx_rich = Ctx(doodads=rich_outside, brief=brief_places); ctx_rich.mi = {'playable': (8, 8, 120, 120)}
    cases.append(('place rich outside scenery not pile', not any('pile density' in m for m in fails(M.place_readability, ctx_rich))))
    pile_inside = [dict(type='Type%02d' % (i % 36), x=50.0, y=50.0) for i in range(700)]
    ctx_pile = Ctx(doodads=pile_inside, brief=brief_places); ctx_pile.mi = {'playable': (8, 8, 120, 120)}
    cases.append(('place pile inside bounds bad', any('pile density' in m for m in fails(M.place_readability, ctx_pile))))
    cases.append(('portrait cleanup missing bad', any('portrait' in m for m in fails(M.story_opening, Ctx(GOOD_SCRIPT.replace('    TransmissionClearAll();\n    vsf_HidePortraits();\n',''))))))
    pos_id = GOOD_SCRIPT + 'bool vsf_IsObjectiveTarget (unit u) {\n    return DistanceBetweenPoints(UnitGetPosition(u), Point(10.0, 10.0)) < 3.0;\n}\n'
    cases.append(('objective position identity bad', any('spawn position' in m for m in fails(M.objective_guard, Ctx(pos_id)))))
    set_id = GOOD_SCRIPT + 'bool vsf_IsObjectiveTarget (unit u) {\n    return UnitGroupHasUnit(vsf_objGroup, u);\n}\n'
    cases.append(('objective unit set identity good', not fails(M.objective_guard, Ctx(set_id))))
    cases.append(('gateway outside pylon bad', len(fails(M.powered_start, Ctx(units=[unit('Pylon',100,72,1),unit('Gateway',108,70,1)]))) == 1))
    cases.append(('gateway inside pylon good', not fails(M.powered_start, Ctx(units=[unit('Pylon',100,72,1),unit('Gateway',105,70,1)]))))
    from sc2forge import techtree as TT
    ol = TT.parse_outline('TECH_RACE: Protoss\nTECH_VERSION: lotv\nTECH_CHAPTER: 1 :: early :: +Gateway, +CyberneticsCore :: levels 1\n')
    cases.append(('warpgate research denied with morph target', 'WarpGateResearch' in TT.tech_chapter('lotv','Protoss',ol,1)['deny_upgrades']))
    ol2 = TT.parse_outline('TECH_RACE: Protoss\nTECH_VERSION: lotv\nTECH_CHAPTER: 1 :: early :: +Gateway, +WarpGate, +CyberneticsCore :: levels 1\n')
    cases.append(('warpgate research usable with morph target', 'WarpGateResearch' not in TT.tech_chapter('lotv','Protoss',ol2,1)['deny_upgrades']))
    cases.append(('ability link chain documented', TT.ability_links('lotv','Protoss')['UpgradeToWarpGate'] == dict(unit='WarpGate', research='WarpGateResearch', building='CyberneticsCore')))
    cases.append(('place unnamed brief', len(fails(M.place_readability, Ctx(doodads=places, brief={'PLACES': 'somewhere'}))) == 1))
    landmark_pile = [dict(type='Type%02d' % (i % 32)) for i in range(286)] + [dict(type='XelNaga_Cavern_Shrine') for _ in range(34)]
    cases.append(('place landmark pile bad', any('landmark' in m for m in fails(M.place_readability, Ctx(doodads=landmark_pile, brief=brief_places)))))
    landmark_ok = [dict(type='Type%02d' % (i % 32)) for i in range(314)] + [dict(type='TempleStatue') for _ in range(6)]
    cases.append(('place single landmark good', not fails(M.place_readability, Ctx(doodads=landmark_ok, brief=brief_places))))
    exp_units = [unit('MineralField', 10 + i * 30, 10, p=0) for i in range(4)]
    cases.append(('empty expansions over budget bad', any('free expansion' in m for m in fails(M.place_readability, Ctx(doodads=places, brief=brief_places, units=exp_units)))))
    cases.append(('declared expansions good', not any('free expansion' in m for m in fails(M.place_readability, Ctx(doodads=places, brief=dict(brief_places, EXPANSIONS='4 :: designed'), units=exp_units)))))
    purpose = ('fully automated MainRun proves opening cover, do-nothing phase, objective flow, every event and dialogue beat, '
               'victory only after positive completion and defeat only under its stated condition')
    ctx = Ctx(brief={'MISSION_TEST_RUN': 'Map_TestRun.SC2Map :: ' + purpose})
    cases.append(('test run missing file', len(fails(M.mission_test_run, ctx)) == 1))
    open(os.path.join(ctx.dir, 'Map_TestRun.SC2Map'), 'wb').write(b'x')
    from sc2forge import reader as _reader
    class _FakeMap:
        def __init__(self, script): self.files = {'MapScript.galaxy': script.encode()}
    _orig = _reader.read_map
    _reader.read_map = lambda path: _FakeMap('TriggerAddEventChatMessage(t, c_playerAny, "-testrun", false); UnitKill(u);')
    cases.append(('chat partial test run bad', len(fails(M.mission_test_run, ctx)) >= 3))
    stages = '\n'.join('    vsf_MainStage("' + s + '", "proves ' + s + '");'
                       for s in ('opening', 'do-nothing', 'objective', 'event', 'dialogue', 'wave', 'victory'))
    stages = stages.replace('vsf_MainStage("do-nothing", "proves do-nothing");',
                            'while (waited < 60) { vsf_MainStage("do-nothing", "remaining " + IntToString(60 - waited)); Wait(10.0, c_timeGame); waited += 10; }')
    spoiler_code = ('bool vsf_spoilerSuppress = false;\nint vsf_spoilerMinimapCover = 0;\nvoid vsf_HidePortraits () { }\nvoid vsf_SetSpoilerSuppress (bool on) { vsf_spoilerSuppress = on; UISetFrameVisible(PlayerGroupAll(), c_syncFrameTypeMinimapPanel, false); if (!on) { UISetFrameVisible(PlayerGroupAll(), c_syncFrameTypeMinimapPanel, true); } if (vsf_spoilerMinimapCover != 0) { DialogSetVisible(vsf_spoilerMinimapCover, PlayerGroupAll(), on); } }\nint vsf_mainDialog = DialogCreate(1100, 120, c_anchorTop, 0, 150, false);\n' + 'bool vsf_spoilerOn = false;\ntrigger vsf_trigSpoiler;\ntrigger vsf_trigMainBlack;\n'
                    'void vsf_MainSpoilerApply () {\n vsf_SetSpoilerSuppress(!vsf_spoilerOn); if (vsf_spoilerOn) { CameraLockInput(1, false); UISetFrameVisible(PlayerGroupAll(), c_syncFrameTypeMinimapPanel, true); CinematicFade(true, 0.5, c_fadeStyleNormal, ColorWithAlpha(0.0, 0.0, 0.0, 0.0), 0.0, false); } else { CinematicFade(false, 0.0, c_fadeStyleNormal, ColorWithAlpha(0.0, 0.0, 0.0, 0.0), 0.0, true); }\n}\n'
                    'bool vsf_MainSpoilerToggle (bool testConds, bool runActions) {\n vsf_spoilerOn = !vsf_spoilerOn; vsf_MainSpoilerApply(); return true;\n}\n'
                    'bool vsf_MainBlackLoop (bool testConds, bool runActions) {\n while (true) { Wait(0.5, c_timeReal); if (!vsf_spoilerOn) { CinematicFade(false, 0.0, c_fadeStyleNormal, ColorWithAlpha(0.0, 0.0, 0.0, 0.0), 0.0, true); } }\n return true;\n}\n'
                    'void vsf_CineRestore (point home) {\n if (vsf_spoilerSuppress) { vsf_SetSpoilerSuppress(true); } else { UISetFrameVisible(PlayerGroupAll(), c_syncFrameTypeMinimapPanel, true); }\n}\n'
                    'void vsf_MainSpoilerSetup () {\n vsf_trigSpoiler = TriggerCreate("vsf_MainSpoilerToggle"); TriggerAddEventChatMessage(vsf_trigSpoiler, 1, "-spoiler", true); vsf_trigMainBlack = TriggerCreate("vsf_MainBlackLoop"); TriggerExecute(vsf_trigMainBlack, true, false); vsf_MainSpoilerApply();\n}\n')
    good_main = ('include "TriggerLibs/NativeLib"\ntrigger vsf_trigMainRun;\nbank vsf_bank;\n' + spoiler_code +
                 'int vsf_mainLabel = c_invalidDialogControlId;\nint vsf_mainSeq = 0;\nbool vsf_victoryPending = false;\nbool vsf_won = false;\nbool vsf_cineCompleted = true;\nvoid vsf_SayFrom (string a, string b, text c, text d, fixed duration, bool cine) {\n if (vsf_spoilerSuppress) { Wait(0.1, c_timeReal); return; }\n TransmissionClearAll(); vsf_HidePortraits();\n}\n'
                 'void vsf_MainLog (string stage, bool ok, string detail) {\n'
                 '    vsf_mainSeq += 1;\n'
                 '    BankValueSetFromString(vsf_bank, "MainRun", IntToString(vsf_mainSeq) + "-" + stage, "MAINRUN PASS " + stage + " " + detail);\n'
                 '    BankSave(vsf_bank);\n}\n'
                 'void vsf_MainStage (string stage, string detail) {\n'
                 '    DialogControlSetPropertyAsText(vsf_mainLabel, c_triggerControlPropertyText, PlayerGroupAll(), StringToText("MAINRUN STAGE " + stage + " - " + detail));\n}\n'
                 'bool vsf_MainRun (bool testConds, bool runActions) {\n'
                 '    int waited; waited = 0;\n'
                 '    vsf_bank = BankLoad("MainRun", 1);\n'
                 '    libNtve_gf_CinematicMode(true, PlayerGroupAll(), 0.0); CameraApplyInfo(1, CameraInfoDefault(), 0.0, -1, 10.0, false); CameraPan(1, Point(10.0, 10.0), 0.0, -1, 10.0, false);\n    while (!vsf_cineCompleted) { Wait(0.5, c_timeReal); }\n    vsf_MainLog("opening", vsf_cineCompleted, "intro done");\n' + stages + '\n'
                 '    UIDisplayMessage(PlayerGroupAll(), c_messageAreaSubtitle, StringToText("MAINRUN PASS opening MAINRUN FAIL none log: Documents\\\\StarCraft II\\\\Accounts\\\\<account>\\\\<region>\\\\Banks\\\\<author-id>\\\\MainRun.SC2Bank"));\n'
                 '    vsf_MainStage("manual-path", "moved objective killed by orders"); if (PortraitVisible(libNtve_gf_CinematicPortrait(4), 1)) { vsf_MainLog("portrait", false, "visible"); }\n'
                 '    vsf_MainLog("cinematic", vsf_cineCompleted, "intro completed");\n'
                 '    vsf_MainLog("victory", vsf_victoryPending && vsf_won, "mission victory fired");\n'
                 '    BankValueSetFromString(vsf_bank, "MainRun", "summary", "MAINRUN PASS 7 FAIL 0");\n    BankSave(vsf_bank);\n    return true;\n}\n'
                 'void vsf_MissionStart () { vsf_trigMainRun = TriggerCreate("vsf_MainRun"); TriggerExecute(vsf_trigMainRun, true, false); }\n'
                 'bool vsf_StartWatchdog (bool testConds, bool runActions) {\n Wait(30.0, c_timeReal); return true;\n}\n'
                 'void vsf_DifficultyDialog () { }\n'
                 'void vsf_MissionInit () {\n vsf_MainSpoilerSetup();\n vsf_DifficultyDialog();\n}\n')
    _reader.read_map = lambda path: _FakeMap(good_main)
    cases.append(('automated mainrun good', not fails(M.mission_test_run, ctx)))
    _reader.read_map = lambda path: _FakeMap(good_main.replace('vsf_MainStage("', 'vsf_MainStageX("'))
    cases.append(('mainrun counts-only no stage display bad', any('current stage' in m for m in fails(M.mission_test_run, ctx))))
    _reader.read_map = lambda path: _FakeMap(good_main + 'void vsf_Fake () { vsf_MainLog("dialogue", true, "played"); }\n')
    cases.append(('mainrun literal-true stage bad', any('literal true' in m for m in fails(M.mission_test_run, ctx))))
    _reader.read_map = lambda path: _FakeMap(good_main.replace('"-spoiler"', '"-show"'))
    cases.append(('mainrun no spoiler toggle bad', any('no exact-match "-spoiler"' in m for m in fails(M.mission_test_run, ctx))))
    _reader.read_map = lambda path: _FakeMap(good_main.replace('"-spoiler", true', '"-spoiler on", true); TriggerAddEventChatMessage(vsf_trigSpoiler, 1, "-spoiler off", true'))
    cases.append(('mainrun spoiler argument forms bad', any('argument form of the -spoiler command' in m for m in fails(M.mission_test_run, ctx))))
    _reader.read_map = lambda path: _FakeMap(good_main.replace('vsf_spoilerOn = !vsf_spoilerOn;', 'vsf_spoilerOn = true;'))
    cases.append(('mainrun spoiler handler does not flip bad', any('does not flip the spoiler state' in m for m in fails(M.mission_test_run, ctx))))
    _reader.read_map = lambda path: _FakeMap(good_main.replace('bool vsf_spoilerOn = false;', 'bool vsf_spoilerOn = true;'))
    cases.append(('mainrun spoiler revealed by default bad', any('defaults to revealed' in m for m in fails(M.mission_test_run, ctx))))
    _reader.read_map = lambda path: _FakeMap(good_main.replace('while (true) { Wait(0.5, c_timeReal); if (!vsf_spoilerOn) { CinematicFade(false, 0.0, c_fadeStyleNormal, ColorWithAlpha(0.0, 0.0, 0.0, 0.0), 0.0, true); } }', 'Wait(0.5, c_timeReal);'))
    cases.append(('mainrun black not reapplied bad', any('not re-applied' in m for m in fails(M.mission_test_run, ctx))))
    _reader.read_map = lambda path: _FakeMap(good_main.replace('trigger vsf_trigMainRun;\n', '') + 'trigger vsf_trigMainRun;\n')
    cases.append(('mainrun use before declaration bad', any('does not compile' in m for m in fails(M.mission_test_run, ctx))))
    _reader.read_map = lambda path: _FakeMap(good_main.replace(' TriggerExecute(vsf_trigMainRun, true, false);', ''))
    cases.append(('mainrun never started bad', any('never started' in m for m in fails(M.mission_test_run, ctx))))
    _reader.read_map = lambda path: _FakeMap(good_main.replace('libNtve_gf_CinematicMode(true, PlayerGroupAll(), 0.0);', 'CameraLockInput(1, true);'))
    cases.append(('mainrun camera lock only bad', any('does not block player input' in m for m in fails(M.mission_test_run, ctx))))
    _reader.read_map = lambda path: _FakeMap(good_main.replace('IntToString(vsf_mainSeq) + "-" + stage', 'stage'))
    cases.append(('mainrun bare stage bank key bad', any('bare stage name' in m for m in fails(M.mission_test_run, ctx))))
    _reader.read_map = lambda path: _FakeMap(good_main.replace('.SC2Bank', ''))
    cases.append(('mainrun bank name only no log location bad', any('log location' in m for m in fails(M.mission_test_run, ctx))))
    _reader.read_map = lambda path: _FakeMap(good_main.replace('Wait(10.0, c_timeGame); waited += 10;', 'Wait(60.0, c_timeGame); waited += 60;'))
    cases.append(('mainrun long real-time wait bad', any('stage-drive fluidly' in m for m in fails(M.mission_test_run, ctx))))
    _reader.read_map = lambda path: _FakeMap(good_main.replace('BankValueSetFromString(vsf_bank, "MainRun", "summary"', 'while (UnitGroupCount(waveGroup, c_unitCountAlive) > 0) { UnitKill(UnitGroupUnit(waveGroup, 1)); }\n    BankValueSetFromString(vsf_bank, "MainRun", "summary"', 1))
    cases.append(('mainrun unbounded kill loop freeze bad', any('unbounded while loop' in m for m in fails(M.mission_test_run, ctx))))
    _reader.read_map = lambda path: _FakeMap(good_main.replace('BankSave(vsf_bank);\n}\nvoid vsf_MainStage', 'BankValueSetFromString(vsf_bank, "MainRun", "summary", "MAINRUN PASS 1 FAIL 0"); BankSave(vsf_bank);\n}\nvoid vsf_MainStage'))
    cases.append(('mainrun intermediate summary bad', any('rewritten after every stage' in m for m in fails(M.mission_test_run, ctx))))
    _reader.read_map = lambda path: _FakeMap(good_main.replace('BankValueSetFromString(vsf_bank, "MainRun", "summary", "MAINRUN PASS 7 FAIL 0");\n    ', ''))
    cases.append(('mainrun no final summary bad', any('never writes a final summary' in m for m in fails(M.mission_test_run, ctx))))
    _reader.read_map = lambda path: _FakeMap(good_main.replace('c_anchorTop, 0, 150', 'c_anchorTop, 0, 10'))
    cases.append(('mainrun dialog overlaps counter bad', any('counter panels' in m for m in fails(M.mission_test_run, ctx))))
    _reader.read_map = lambda path: _FakeMap(good_main.replace('CameraPan(1, Point(10.0, 10.0), 0.0, -1, 10.0, false);', 'CameraPan(1, Point(10.0, 10.0), 0.5, -1.0, -1.0, false);'))
    cases.append(('mainrun unstable camera pan bad', any('unset (-1, -1)' in m for m in fails(M.mission_test_run, ctx))))
    _reader.read_map = lambda path: _FakeMap(good_main.replace('PortraitVisible', 'PortraitGone'))
    cases.append(('mainrun no portrait assert bad', any('portrait visibility' in m for m in fails(M.mission_test_run, ctx))))
    _reader.read_map = lambda path: _FakeMap(good_main.replace('vsf_cineCompleted', 'true'))
    cases.append(('mainrun no cinematic assert bad', any('cinematic stage' in m for m in fails(M.mission_test_run, ctx))))
    _reader.read_map = lambda path: _FakeMap(good_main.replace('manual-path', 'objective'))
    cases.append(('mainrun no manual path bad', any('manual-path' in m for m in fails(M.mission_test_run, ctx))))
    _reader.read_map = lambda path: _FakeMap(good_main.replace('vsf_SetSpoilerSuppress(!vsf_spoilerOn); ', ''))
    cases.append(('mainrun spoiler fade only bad', any('only fades black' in m for m in fails(M.mission_test_run, ctx))))
    _reader.read_map = lambda path: _FakeMap(good_main.replace('if (vsf_spoilerSuppress)', 'if (false)'))
    cases.append(('mainrun say ignores spoiler bad', any('ignores spoiler suppression' in m for m in fails(M.mission_test_run, ctx))))
    _reader.read_map = lambda path: _FakeMap(good_main.replace('vsf_spoilerMinimapCover', 'vsf_minimapCoverGone'))
    cases.append(('mainrun spoiler minimap cover missing bad', any('minimap visible' in m and 'vsf_spoilerMinimapCover' in m for m in fails(M.mission_test_run, ctx))))
    _reader.read_map = lambda path: _FakeMap(good_main.replace('c_syncFrameTypeMinimapPanel', 'c_syncFrameTypeAlertPanel'))
    cases.append(('mainrun spoiler minimap panel not hidden bad', any('minimap visible' in m and 'c_syncFrameTypeMinimapPanel' in m for m in fails(M.mission_test_run, ctx))))
    _reader.read_map = lambda path: _FakeMap(good_main.replace('BankValueSetFromString(vsf_bank, "MainRun", "summary"', 'GameOver(1, c_gameOverVictory, true, true); BankValueSetFromString(vsf_bank, "MainRun", "summary"', 1))
    cases.append(('mainrun self-triggered gameover bad', any('calls GameOver itself' in m for m in fails(M.mission_test_run, ctx))))
    _reader.read_map = lambda path: _FakeMap(good_main.replace('CameraLockInput(1, false); ', ''))
    cases.append(('mainrun revealed camera locked bad', any('camera control' in m for m in fails(M.mission_test_run, ctx))))
    _reader.read_map = lambda path: _FakeMap(good_main.replace('c_syncFrameTypeMinimapPanel, true', 'c_syncFrameTypeMinimapPanel, false'))
    cases.append(('mainrun revealed minimap not restored bad', any('restore the minimap' in m for m in fails(M.mission_test_run, ctx))))
    _reader.read_map = lambda path: _FakeMap(good_main.replace('else { UISetFrameVisible(PlayerGroupAll(), c_syncFrameTypeMinimapPanel, true); }', ''))
    cases.append(('mainrun cinematic restore minimap bad', any('cinematic restore does not re-show the minimap' in m for m in fails(M.mission_test_run, ctx))))
    _reader.read_map = lambda path: _FakeMap(good_main.replace('while (!vsf_cineCompleted) { Wait(0.5, c_timeReal); }', 'while (false) { Wait(0.5, c_timeReal); }'))
    cases.append(('mainrun stages during intro bad', any('does not wait for intro completion' in m for m in fails(M.mission_test_run, ctx))))
    _reader.read_map = lambda path: _FakeMap(good_main.replace('vsf_victoryPending && vsf_won', 'vsf_mainSeq > 0'))
    cases.append(('mainrun victory no pending assert bad', any('does not assert the mission victory' in m for m in fails(M.mission_test_run, ctx))))
    cases.append(('portrait wait for load bad', any('PortraitWaitForLoad' in m for m in fails(M.story_opening, Ctx(GOOD_SCRIPT.replace('Wait(duration + 0.5, c_timeReal);', 'PortraitWaitForLoad(1); Wait(duration + 0.5, c_timeReal);'))))))
    _reader.read_map = lambda path: _FakeMap(good_main.replace('vsf_MainSpoilerSetup();\n vsf_DifficultyDialog();', 'vsf_DifficultyDialog();'))
    cases.append(('mainrun spoiler setup not at map init bad', any('map init before the difficulty dialog' in m for m in fails(M.mission_test_run, ctx))))
    _reader.read_map = lambda path: _FakeMap(good_main.replace('vsf_StartWatchdog', 'vsf_WatchdogGone'))
    cases.append(('mainrun no start watchdog bad', any('watchdog' in m for m in fails(M.mission_test_run, ctx))))
    _reader.read_map = _orig
    type_only = GOOD_SCRIPT + 'bool vsf_Count (bool testConds, bool runActions) { int left = UnitGroupCount(UnitGroup("SporeCrawler", 2, RegionEntireMap(), UnitFilter(0, 0, 0, 0), 0), c_unitCountAlive); if (vsf_targetsKilled >= 3 && left <= 0) { return true; } return true; }\n'
    five = [unit('SporeCrawler', 10 + i * 4, 40) for i in range(5)]
    cases.append(('objective type-only counting bad', any('unit type alone' in m for m in fails(M.objective_guard, Ctx(type_only, units=five)))))
    identity = type_only.replace('vsf_Count', 'vsf_ObjectiveColoniesLeft')
    cases.append(('objective identity counting good', not any('unit type alone' in m for m in fails(M.objective_guard, Ctx(identity, units=five)))))
    cases.append(('test run absent', len(fails(M.mission_test_run, Ctx())) == 1))
    # Starting resources (MIS-START-02): melee default 50/0, anything else declared and matching.
    def res_script(minerals, gas):
        return ('void vsf_MissionInit () {\n    vsf_InitPlayers();\n}\n'
                'void vsf_InitPlayers () {\n'
                '    PlayerModifyPropertyInt(p, c_playerPropMinerals, c_playerPropOperSetTo, %d);\n'
                '    PlayerModifyPropertyInt(p, c_playerPropVespene, c_playerPropOperSetTo, %d);\n}\n' % (minerals, gas))
    cases.append(('start resources melee default good', not fails(K.start_resources, Ctx(res_script(50, 0)))))
    cases.append(('start resources undeclared change bad', any('undeclared starting resources 200/100' in m for m in fails(K.start_resources, Ctx(res_script(200, 100))))))
    cases.append(('start resources undeclared gas only bad', any('undeclared starting resources 50/100' in m for m in fails(K.start_resources, Ctx(res_script(50, 100))))))
    decl = {'START_RESOURCES': '200/100 :: the landing force brought a war chest for the first push'}
    cases.append(('start resources declared match good', not fails(K.start_resources, Ctx(res_script(200, 100), brief=decl))))
    cases.append(('start resources declared gas mismatch bad', any('do not match the brief declaration' in m for m in fails(K.start_resources, Ctx(res_script(200, 50), brief=decl)))))
    cases.append(('start resources declared minerals mismatch bad', any('do not match the brief declaration' in m for m in fails(K.start_resources, Ctx(res_script(50, 100), brief=decl)))))
    nb_brief = {'NO_BASE': 'an infiltration with a hero squad and no production at all here',
                'START_RESOURCES': '0/0 :: the pack was cut off and has nothing to spend anywhere'}
    cases.append(('start resources 0/0 no-base declared good', not fails(K.start_resources, Ctx(res_script(0, 0), brief=nb_brief))))
    cases.append(('start resources 0/0 without no-base bad', any('starting minerals set to 0' in m for m in fails(K.start_resources, Ctx(res_script(0, 0), brief={'START_RESOURCES': nb_brief['START_RESOURCES']})))) )
    # Plot logic (MIS-PLOT-01): key target without cause/effect/consequence chain fails.
    plot_brief = {k: 'x' for k in K.REQ_MISSION}
    plot_brief.update({'TARGET_DURATION': '18 minutes', 'CHARACTERS': 'A - role - trait - goal - flaw', 'PREVIOUS_MAPS': 'none', 'DIFFICULTY_TABLE': '70 100 130 160', 'TITLE': 'T'})
    def plot_ctx(text):
        c = Ctx(brief=plot_brief); c.manifest = {'title': 'T'}; c.text = lambda name: text; return c
    cases.append(('plot logic missing bad', any('plot-logic chain' in m for m in fails(K.design_brief, plot_ctx('KEY_TARGETS: VSF_Spire :: destroyable-early :: it blocks the corridor\n')))))
    cases.append(('plot logic chain good', not any('plot-logic chain' in m for m in fails(K.design_brief, plot_ctx('KEY_TARGETS: VSF_Spire :: destroyable-early :: stops the shelling\nPLOT_LOGIC: VSF_Spire :: grown around a stolen crystal to shell the landing :: shells fly to the beachhead and detonate :: destroying it stops its shells so the fleet can land\n')))))
    # Distinct custom models (MIS-CUSTOM-07): shared model base fails, distinct passes that rule.
    def model_ctx(base2):
        c = Ctx(script='TechTreeUnitHelp(1, "VSF_A", true); TechTreeUnitHelp(1, "VSF_B", true); HelpPanelAddHint(1, "x");')
        gd = 'Base.SC2Data' + chr(92) + 'GameData' + chr(92)
        c.files[gd+'UnitData.xml'] = b'<Catalog><CUnit id="VSF_A" parent="Immortal"/><CUnit id="VSF_B" parent="EvolutionChamber"/></Catalog>'
        c.files[gd+'ActorData.xml'] = b'<Catalog><CActorUnit id="VSF_A" unitName="VSF_A"><Model value="VSF_AModel"/><PlacementModel value="VSF_AModel"/><BuildModel value="VSF_AModel"/></CActorUnit><CActorUnit id="VSF_B" unitName="VSF_B"><Model value="VSF_BModel"/></CActorUnit></Catalog>'
        c.files[gd+'ModelData.xml'] = ('<Catalog><CModel id="VSF_AModel" parent="Colossus"/><CModel id="VSF_BModel" parent="%s"/></Catalog>' % base2).encode()
        c.files['enUS.SC2Data' + chr(92) + 'LocalizedData' + chr(92) + 'GameStrings.txt'] = b'Unit/Name/VSF_A=A\nUnit/Name/VSF_B=B\n'
        c.manifest['custom'] = [
            {'kind':'model','id':'VSF_AModel','base':'Colossus'},
            {'kind':'model','id':'VSF_BModel','base':base2},
            {'kind':'unit','id':'VSF_A','model':'VSF_AModel'},
            {'kind':'unit','id':'VSF_B','model':'VSF_BModel'}]
        c.text = lambda name: 'CUSTOM_PURPOSE: VSF_A :: objective mechanic it serves :: why the mission needs it placed\nCUSTOM_PURPOSE: VSF_B :: objective mechanic it serves :: why the mission needs it placed\n'
        return c
    cases.append(('shared custom model bad', any('share the same model' in m for m in fails(K.custom_content, model_ctx('Colossus')))))
    cases.append(('distinct custom models good', not any('share the same model' in m for m in fails(K.custom_content, model_ctx('GreaterSpire')))))
    # Mover chain + buildable + declarations (MIS-CUSTOM-07).
    def chain_ctx(mover, build_slot=True, decl=True):
        c = model_ctx('GreaterSpire')
        gd = 'Base.SC2Data' + chr(92) + 'GameData' + chr(92)
        c.files[gd+'UnitData.xml'] = b'<Catalog><CUnit id="VSF_A" parent="PhotonCannon"><SubgroupPriority value="1"/><FlagArray index="ArmySelect" value="0"/><CostResource index="Minerals" value="200"/></CUnit><CUnit id="VSF_B" parent="EvolutionChamber"/><CUnit id="VSF_BoltWeapon" parent="MISSILE"/><CUnit id="Probe"><CardLayouts index="1"><LayoutButtons Face="VSF_A" Type="AbilCmd" AbilCmd="ProtossBuild,Build9" Row="1" Column="2"/></CardLayouts></CUnit></Catalog>'
        c.files[gd+'EffectData.xml'] = b'<Catalog><CEffectLaunchMissile id="VSF_BoltLaunch" parent="ParticleDisruptors"><AmmoUnit value="VSF_BoltWeapon"/><ImpactEffect value="VSF_BoltDamage"/></CEffectLaunchMissile><CEffectDamage id="VSF_BoltDamage"><Amount value="20"/></CEffectDamage></Catalog>'
        c.files[gd+'ActorData.xml'] = b'<Catalog><CActorUnit id="VSF_A" unitName="VSF_A"><Model value="VSF_AModel"/><PlacementModel value="VSF_AModel"/><BuildModel value="VSF_AModel"/></CActorUnit><CActorUnit id="VSF_B" unitName="VSF_B"><Model value="VSF_BModel"/></CActorUnit><CActorMissile id="VSF_BoltMissile" parent="GenericAttackMissile" unitName="VSF_BoltWeapon"><Model value="VSF_BoltWeapon"/></CActorMissile></Catalog>'
        c.files[gd+'AbilData.xml'] = ('<Catalog><CAbilBuild id="ProtossBuild">%s</CAbilBuild></Catalog>' % ('<InfoArray index="Build9" Unit="VSF_A" Time="45"><Button DefaultButtonFace="VSF_A"/></InfoArray>' if build_slot else '')).encode()
        c.files[gd+'ButtonData.xml'] = b'<Catalog><CButton id="VSF_A"><Icon value="Assets\\Textures\\btn-a.dds"/></CButton></Catalog>'
        c.files['Assets\\Textures\\btn-a.dds'] = b'x'
        c.files['enUS.SC2Data' + chr(92) + 'LocalizedData' + chr(92) + 'GameStrings.txt'] = b'Unit/Name/VSF_A=A\nUnit/Name/VSF_B=B\nButton/Name/VSF_A=Warp In A\nButton/Tooltip/VSF_A=Warp in a A. Static defence.\n'
        if mover:
            c.files[gd+'MoverData.xml'] = b'<Catalog><CMoverMissile id="VSF_BoltWeapon" parent="MissileDefault"/></Catalog>'
        for _d in c.manifest['custom']:
            if _d.get('id') == 'VSF_A' and _d.get('kind') == 'unit':
                _d.update(name='A', role='distinct long-range defence, no detector',
                          buildable={'builder':'Probe','build_ability':'ProtossBuild','slot':'Build9','time':45})
        c.manifest['custom'] += [
            {'kind':'override','cls':'CAbilBuild','id':'ProtossBuild'},
            {'kind':'override','cls':'CUnit','id':'Probe'}]
        if decl:
            base = c.text
            c.text = lambda name: base(name) + 'QUALITY_COMPARISON: VSF_A vs PhotonCannon, VSF_B vs GreaterSpire\nANIMATION_AUDIT: VSF_A idle attack work n/a, VSF_B idle attack work n/a\n'
        return c
    cases.append(('missile weapon without mover bad', any('invalid mover' in m for m in fails(K.custom_content, chain_ctx(False)))))
    cases.append(('missile weapon with mover good', not any('invalid mover' in m for m in fails(K.custom_content, chain_ctx(True)))))
    cases.append(('buildable without build slot bad', any('no worker can' in m for m in fails(K.custom_content, chain_ctx(True, build_slot=False)))))
    cases.append(('buildable complete good', not any('buildable structure' in m for m in fails(K.custom_content, chain_ctx(True)))))
    cases.append(('quality/animation declaration missing bad', any('QUALITY_COMPARISON declaration' in m for m in fails(K.custom_content, chain_ctx(True, decl=False)))))
    def mut_ctx(old, new, key='UnitData.xml'):
        c = chain_ctx(True); gd = 'Base.SC2Data' + chr(92) + 'GameData' + chr(92)
        c.files[gd+key] = c.files[gd+key].replace(old.encode(), new.encode()); return c
    cases.append(('buildable unit-level subgroup bad', any('SubgroupPriority' in m for m in fails(K.custom_content, mut_ctx('<SubgroupPriority value="1"/>', '<SubgroupPriority value="99"/>')))))
    cases.append(('wireframe unindexed append bad', any('appends to the inherited' in m for m in fails(K.custom_content, mut_ctx('<Model value="VSF_BModel"/>', '<Model value="VSF_BModel"/><Wireframe><Image value="Assets/Textures/w.dds"/></Wireframe>', 'ActorData.xml')))))
    cases.append(('wireframe indexed replace good', not any('appends to the inherited' in m for m in fails(K.custom_content, mut_ctx('<Model value="VSF_BModel"/>', '<Model value="VSF_BModel"/><Wireframe><Image index="0" value="Assets/Textures/w.dds"/></Wireframe>', 'ActorData.xml')))))
    # Delivery ZIP contents: declared test artifacts must ship inside the ZIP (MIS-TEST-01).
    d = tempfile.mkdtemp()
    open(os.path.join(d, 'Design_Brief.md'), 'w').write(
        'MISSION_TEST_RUN: Map_TestRun.SC2Map :: purpose\nUNIT_TEST_MAP: Map_UnitTest.SC2Map\nUNIT_TEST_RUNTIME: 5 minutes\n')
    arts = D.declared_test_artifacts(d)
    cases.append(('declared artifacts parsed generally', arts == [('MISSION_TEST_RUN', 'Map_TestRun.SC2Map'), ('UNIT_TEST_MAP', 'Map_UnitTest.SC2Map')]))
    zp = os.path.join(d, 'out.zip')
    with zipfile.ZipFile(zp, 'w') as z: z.writestr('Map.SC2Map', 'x')
    cases.append(('zip missing declared test run detected', D.verify_zip_contents(zp, ['Map.SC2Map', 'Map_TestRun.SC2Map']) == ['Map_TestRun.SC2Map']))
    with zipfile.ZipFile(zp, 'w') as z:
        z.writestr('Map.SC2Map', 'x'); z.writestr('Map_TestRun.SC2Map', 'x'); z.writestr('Map_UnitTest.SC2Map', 'x')
    cases.append(('zip with declared artifacts complete', D.verify_zip_contents(zp, ['Map.SC2Map'] + [fn for _, fn in arts]) == []))
    # Galaxy illegal escapes (EDITOR-08): single-backslash asset path fails script load in game.
    esc_bad = 'void vsf_X () { HelpPanelAddHint(g, t, t, "Assets' + chr(92) + 'Textures' + chr(92) + 'btn-x.dds"); }'
    esc_good = 'void vsf_X () { HelpPanelAddHint(g, t, t, "Assets' + chr(92)*2 + 'Textures' + chr(92)*2 + 'btn-x.dds"); }'
    cases.append(('galaxy illegal escape bad', len(K.galaxy_illegal_escapes(esc_bad)) == 2))
    cases.append(('galaxy escaped path good', K.galaxy_illegal_escapes(esc_good) == []))
    cases.append(('galaxy forward slash path good', K.galaxy_illegal_escapes('void vsf_X () { f("Assets/Textures/btn-x.dds"); }') == []))
    cases.append(('galaxy escape in comment ignored', K.galaxy_illegal_escapes('// "Assets' + chr(92) + 'Textures"\nvoid vsf_X () {}') == []))
    # Imported-model texture references: backslash or unshipped texture fails, shipped/declared passes.
    import checks_unit_models as UM
    m3 = b'43DM' + b' Assets' + chr(92).encode() + b'Textures' + chr(92).encode() + b'x-diffuse.dds '
    sel = [('Assets/Units/Zerg/EchoSpire/EchoSpire.m3', m3)]
    cases.append(('model texture backslash bad', any('backslashes' in m for s, m in UM.texture_findings({}, sel) if s == 'FAIL')))
    m3f = b'43DM Assets/Textures/x-diffuse.dds '
    self_ = [('Assets/Units/Zerg/EchoSpire/EchoSpire.m3', m3f)]
    cases.append(('model texture unshipped bad', any('not shipped' in m for s, m in UM.texture_findings({}, self_) if s == 'FAIL')))
    import struct as _st
    def _dds(mips):
        payload = 0; cw = ch = 64
        for _ in range(mips):
            payload += max(1, (cw + 3) // 4) * max(1, (ch + 3) // 4) * 16
            cw, ch = max(1, cw // 2), max(1, ch // 2)
        hdr = bytearray(128); hdr[:4] = b'DDS '
        _st.pack_into('<2I', hdr, 12, 64, 64); _st.pack_into('<I', hdr, 28, mips); hdr[84:88] = b'DXT5'
        return bytes(hdr) + bytes(payload)
    cases.append(('model texture shipped good', UM.texture_findings({'Assets/Textures/x-diffuse.dds': _dds(7)}, self_) == []))
    cases.append(('model texture no-mip bad', any('mipmap' in m for s, m in UM.texture_findings({'Assets/Textures/x-diffuse.dds': _dds(1)}, self_) if s == 'FAIL')))
    cases.append(('model texture declared stock good', UM.texture_findings({}, self_, 'STOCK_TEXTURE: Assets/Textures/x-diffuse.dds') == []))
    bad = [n for n, ok in cases if not ok]
    for n, ok in cases: print(('PASS ' if ok else 'FAIL ') + n)
    print('selftest_mission_opening: %d FAIL of %d' % (len(bad), len(cases)))
    return 1 if bad else 0

if __name__ == '__main__':
    sys.exit(main())
