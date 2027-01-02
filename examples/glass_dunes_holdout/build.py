#!/usr/bin/env python3
"""STRUCTURE-ONLY EXAMPLE (not a design to copy): a hold-out mission on Shakuras showing scripted waves from a visible
enemy base next to the melee AI, an enemy outpost, two voiced lines in sequence and a timed objective.
Build:  python3 tools/build.py examples/glass_dunes_holdout/build.py output/glass_dunes/GlassDunes.SC2Map"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools', 'lib'))
from sc2forge.mission import MapProject

def make():
    m = MapProject('Glass Dunes Holdout (structure example)', 128, 128, tileset='ShakurasTemple', kind='mission', seed=31337)
    m.description = 'Structure-only example: hold the temple plateau for twelve minutes.'
    t = m.terrain; L, B, R, T = m.playable
    for r in (('rect', 0, 0, 128, B), ('rect', 0, T, 128, 128), ('rect', 0, 0, L, 128), ('rect', R, 0, 128, 128)): t.level(r, 0)
    t.level(t.blob(64, 30, 23, 0.08), 2); t.level(('circle', 64, 26, 13), 3)
    t.ramp(74, 36, 4); t.ramp(50.5, 43.5, 5); t.ramp(79.5, 45.5, 4)
    t.level(t.blob(30, 100, 16, 0.15), 2); t.ramp(41, 89, 6)
    t.level(t.blob(100, 96, 13, 0.2), 2); t.ramp(89.5, 85.5, 7)
    t.level(t.blob(64, 72, 9, 0.3), 0); t.level(t.blob(22, 50, 7, 0.3), 0); t.level(t.blob(108, 56, 7, 0.3), 0)
    t.roughen(0.3); t.noise_paint(1, 12, 0.5); t.noise_paint(6, 7, 0.65); t.paint(('circle', 64, 26, 12), 7, 0.9); t.noise_paint(3, 10, 0.55)
    m.player(1, 'Prot', 'Temple Guard', start=(63.5, 24.5))
    m.computer(2, 'Terr', 'Dune Raiders', start=(28.5, 102.5))
    m.base((63.5, 24.5), 'SW', owner=1, workers=10)
    m.base((28.5, 102.5), 'NW', owner=2, workers=14)
    m.base((101.5, 98.5), 'NE', owner=2, workers=8, hall='CommandCenter')
    m.base((100.5, 24.5), 'SE'); m.base((18.5, 70.5), 'NW')
    m.unit('Barracks', 38.5, 94.5, 2); m.unit('Factory', 32.5, 92.5, 2)
    for typ,x,y in [('EngineeringBay',20.5,96.5),('Bunker',34.5,96.5),('Marine',36.5,98.5),('Marine',34.5,100.5),('Marauder',32.5,96.5),('Hellion',30.5,94.5),
                    ('Barracks',94.5,104.5),('Factory',106.5,92.5),('Bunker',96.5,92.5),('Marine',98.5,94.5),('Marine',100.5,92.5),('Marauder',104.5,94.5),('Hellion',102.5,90.5)]:
        m.unit(typ,x,y,2)
    m.shape_outline(inset=(3, 12), lobes=3)
    m.dress_edges(['ShakurasRuinDebris', 'ShakurasTempleWallDebris', 'Rock', 'RockLarge', 'ShakurasBrush', 'ShakurasFoliage', 'ShakurasTree', 'Shakuras_SandDriftsLarge', 'Shakuras_Vines_Cliffs', 'Shakuras_SmallBrush'])
    # Landmarks are singular composed pieces, not scatter (GEN-DOOD-04): dress with debris/brush.
    m.doodad('ShakurasArchway', 64.5, 64.5, scale=1.0, rotation=0)
    m.decorate(['ShakurasRuinDebris', 'ShakurasTempleWallDebris', 'Rock', 'Shakuras_SandDriftsLarge', 'Shakuras_Vines_Cliffs', 'Shakuras_Stone_Temple_Rubble', 'Shakuras_City_Debris', 'RockSmall','AiurTree','AiurFoliage','AiurUnderbrush','Aiur_Overgrowth','Aiur_Trees_Regular','ShakurasBrush','Shakuras_SmallBrush'], 205, 'edges', min_dist=1.6, groups=(2, 5))
    m.decorate(['Shakuras_Banners_Destroyed', 'RockLarge', 'ShakurasCurtain', 'Shakuras_PowerCrystal', 'CrystalLarge','AiurFoliage','ShakurasBrush','AiurUnderbrush','Aiur_Plantlife','BelShirFoliage','AiurTree','ShakurasRuinDebris','Shakuras_City_Debris_Splat'], 138, 'low', min_dist=2.4, groups=(2, 5))
    m.decorate(['ShakurasBrush', 'ShakurasFoliage', 'ShakurasTree', 'Shakuras_Banner_Torn', 'Shakuras_SmallBrush', 'Shakuras_SmallBrush_Windy', 'Shakuras_TallGrass', 'Shakuras_TallGrass_Windy', 'Shakuras_Highway', 'Shakuras_Temple_PlatesGiant','AiurFoliage_Ex2','Aiur_City_Weeds','BelShirTree','AiurTree_Ex2','Aiur_Trees_Tall'], 205, 'open', min_dist=3.2, groups=(2, 5))
    m.speaker('Praetor Ivael', 'DarkTemplar', 'am_adam', 'male', race='protoss', faction='nerazim', importance='major', age='old', role='temple commander', fx='protoss',
              intro='briefing:Praetor Ivael opens the mission briefing and names the temple he holds')
    m.speaker('Raider Chief Sorn', 'Marine', 'am_eric', 'male', race='terran', importance='recurring', age='adult', role='raider leader', fx='terran-radio',
              intro='visual:the camera shows Sorn with his raider camp on the north dunes before he speaks')
    a = m.say('G01', 'DarkTemplar', 'Praetor Ivael', 'The raiders gather in the north dunes. Hold the temple until the shield wakes.', 'am_adam', delivery='emotion: calm, pace: slow')
    b = m.say('G02', 'Marine', 'Raider Chief Sorn', 'A temple full of crystals and three guards? I like those odds.', 'am_eric', delivery='emotion: smug, pace: quick')
    c = m.say('G03', 'DarkTemplar', 'Praetor Ivael', 'The first raiders are at the gate. Let the temple guard answer.', 'am_adam', delivery='emotion: urgent')
    d = m.say('G04', 'DarkTemplar', 'Praetor Ivael', 'Siege tanks on the dunes. The shield must wake before they reach range.', 'am_adam', delivery='emotion: grave')
    e = m.say('G05', 'DarkTemplar', 'Praetor Ivael', 'The shield wakes. The temple holds.', 'am_adam', delivery='emotion: relieved')
    f = m.say('G06', 'DarkTemplar', 'Praetor Ivael', 'Hellions on the east dune. Pull the guard back to the temple steps.', 'am_adam', delivery='emotion: urgent')
    intro = m.cinematic('intro', [
        ('fade', 'in', 0.5),
        ('shot', 28.5, 102.5, 34.0, 45.0, 90.0, 0.1, 1.0),
        ('temp', 'raider', 'Marine', 2, 34.5, 96.5, 300.0, 50.5, 70.5),
        ('temp', 'raiderB', 'Marine', 2, 36.5, 98.5, 300.0, 52.5, 72.5),
        ('temp', 'raiderC', 'Marauder', 2, 32.5, 94.5, 300.0, 48.5, 68.5),
        ('temp', 'raiderD', 'Hellion', 2, 38.5, 94.5, 300.0, 54.5, 70.5),
        ('say', b),
        ('shot', 63.5, 30.0, 30.0, 45.0, 95.0, 4.0, 0.5),
        ('temp', 'guardA', 'Zealot', 1, 60.5, 28.5, 90.0, 60.5, 36.5),
        ('temp', 'guardB', 'Zealot', 1, 66.5, 28.5, 90.0, 66.5, 36.5),
        ('temp', 'guardC', 'Stalker', 1, 63.5, 30.5, 90.0, 63.5, 38.5),
        ('say', a),
        ('attack', 'guardA', 58.5, 42.5),
        ('shot', 63.5, 24.5, 26.0, 50.0, 90.0, 2.0, 0.5),
    ], home=(63.5, 24.5), role='intro')
    outro = m.cinematic('outro', [
        ('shot', 63.5, 26.0, 24.0, 45.0, 90.0, 0.1, 0.5),
        ('say', e),
        ('shot', 63.5, 40.0, 42.0, 50.0, 90.0, 3.0, 1.0),
    ], home=(63.5, 24.5), role='outro')
    m.mission_code('''
int vsf_objHold = c_invalidObjectiveId;
timer vsf_holdTimer;
trigger vsf_trigWin;
trigger vsf_trigWaves;

bool vsf_Win (bool testConds, bool runActions) {
    ObjectiveSetState(vsf_objHold, c_objectiveStateCompleted);
    %s
    GameOver(1, c_gameOverVictory, true, true);
    return true;
}

bool vsf_Waves (bool testConds, bool runActions) {
    Wait(150.0, c_timeGame);
    %s
    vsf_Wave(2, "Marine", 6, Point(38.0, 90.0), Point(62.0, 26.0));
    Wait(150.0, c_timeGame);
    vsf_Wave(2, "Marauder", 4, Point(38.0, 90.0), Point(62.0, 26.0));
    Wait(150.0, c_timeGame);
    %s
    vsf_Wave(2, "Hellion", 5, Point(96.0, 90.0), Point(62.0, 26.0));
    Wait(120.0, c_timeGame);
    %s
    vsf_Wave(2, "SiegeTank", 2, Point(38.0, 90.0), Point(62.0, 30.0));
    return true;
}

void vsf_MissionStart () {
    vsf_objHold = ObjectiveCreate(StringToText("Hold the Temple"), StringToText("Keep the temple nexus alive for 12 minutes."), c_objectiveStateActive, true);
    vsf_holdTimer = TimerCreate();
    TimerStart(vsf_holdTimer, 720.0, false, c_timeGame);
    vsf_trigWin = TriggerCreate("vsf_Win");
    TriggerAddEventTimer(vsf_trigWin, vsf_holdTimer);
    vsf_trigWaves = TriggerCreate("vsf_Waves");
    TriggerExecute(vsf_trigWaves, true, false);
    %s
}''' % (outro, c, f, d, intro))
    m.easy_tier([2], share=0.3)
    m.set_loading_screen(title='Glass Dunes Holdout', tip='Fortify the ramps before the next wave arrives.',
                         body='Raiders cross the glass dunes toward a temple whose shield needs twelve minutes to wake.')
    return m

if __name__ == '__main__':
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'output', 'glass_dunes', 'GlassDunes.SC2Map')
    print(make().build(out))
