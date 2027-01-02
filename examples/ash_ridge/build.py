#!/usr/bin/env python3
"""STRUCTURE-ONLY EXAMPLE (not a design to copy): a small 1v1 mission on Char showing the API -
two cliff mains with ramps, naturals, a central hill, chasms, AI opponent, difficulty dialog, one voiced line.
Build:  python3 tools/build.py examples/ash_ridge/build.py"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools', 'lib'))
from sc2forge.mission import MapProject

def make():
    m = MapProject('Ash Ridge (structure example)', 128, 128, tileset='VolcanoIsle', kind='mission', seed=4242)
    m.description = 'Structure-only example for StarSkillForge. Destroy the brood on the far ridge.'
    t = m.terrain
    L, B, R, T = m.playable
    t.level(('rect', 0, 0, 128, B), 0); t.level(('rect', 0, T, 128, 128), 0)
    t.level(('rect', 0, 0, L, 128), 0); t.level(('rect', R, 0, 128, 128), 0)
    for (cx, cy), d in (((26, 26), 4), ((102, 102), 7)):
        t.level(('circle', cx, cy, 18), 2)
    t.ramp(38.5, 38.5, 4); t.ramp(89.5, 89.5, 7)
    t.level(('circle', 64, 64, 10), 2); t.ramp(57, 57, 7); t.ramp(71, 71, 4)
    t.level(t.blob(40, 92, 9, 0.2), 0); t.level(t.blob(88, 36, 9, 0.2), 0)
    t.level(t.blob(20, 106, 8, 0.2), 3); t.level(t.blob(108, 22, 8, 0.2), 3)
    t.roughen(0.25)
    t.noise_paint(2, scale=14, threshold=0.5); t.noise_paint(5, scale=8, threshold=0.62)
    t.paint(('circle', 26, 26, 16), 3, 0.8); t.paint(('circle', 102, 102, 16), 3, 0.8)
    m.player(1, 'Terr', 'Ridge Militia', start=(26.5, 26.5))
    m.computer(2, 'Zerg', 'Ash Brood', start=(101.5, 101.5))
    m.base((26.5, 26.5), 'SW', owner=1, workers=12)
    m.base((101.5, 101.5), 'NE', owner=2, workers=12)
    m.base((52.5, 20.5), 'SE'); m.base((75.5, 107.5), 'NW')
    m.base((18.5, 66.5), 'NW'); m.base((109.5, 61.5), 'SE')
    for typ,x,y in [('SpawningPool',94.5,108.5),('RoachWarren',108.5,108.5),('SpineCrawler',94.5,94.5),('SporeCrawler',108.5,94.5),
                    ('Zergling',96.5,98.5),('Zergling',98.5,96.5),('Roach',104.5,96.5),('Queen',101.5,106.5),('CreepTumorBurrowed',98.5,104.5)]:
        m.unit(typ,x,y,2)
    m.shape_outline(inset=(3, 12), lobes=3)
    m.dress_edges(['CharDuneRock', 'CharDuneRockLarge', 'CharRock', 'CharCrystal', 'CharCrystalLarge', 'CharTendrils', 'CharWeed', 'CharSpineLarge', 'CharCliffStructureSmall', 'CharBridge'])
    m.decorate(['CharDuneRock', 'CharDuneRockLarge', 'CharRock', 'CharCrystal', 'CharRockLarge', 'CharSpineLarge', 'CharWeed', 'CharCliffStructureSmall', 'CharRibs', 'CharHorn', 'CharClaws'], 210, 'edges', min_dist=1.6, groups=(2, 5), max_type_share=0.15)
    m.decorate(['CharDuneRockGiant', 'CharCrystalLarge', 'CharTendrils', 'CharCrystalHuge', 'CharCliffStructureLarge', 'CharIntestines', 'CharArm', 'CharWorm', 'CharBlisterEgg', 'CharGlowingPods'], 170, 'low', min_dist=2.2, groups=(2, 5), max_type_share=0.15)
    m.decorate(['CharFlowerSmall', 'CharWeed', 'CharCrater', 'CharFlower', 'CharFoliage', 'CharTree', 'CharTendrilsCliff', 'RockSmall', 'Rock', 'CrystalLarge'], 170, 'open', min_dist=3.2, groups=(2, 5), max_type_share=0.15)
    m.speaker('Sergeant Hale', 'Marine', 'am_michael', 'male', race='terran', importance='major', age='adult', role='militia sergeant', fx='terran-radio',
              intro='briefing:Sergeant Hale briefs the commander by name in the opening transmission')
    line = m.say('L01', 'Marine', 'Sergeant Hale', 'Commander, the brood is digging in on the far ridge. Burn it out before it spreads.', delivery='emotion: urgent, pace: brisk')
    mid1 = m.say('L02', 'Marine', 'Sergeant Hale', 'The central hill is ours. Their ridge is just beyond it.', delivery='emotion: calm')
    mid2 = m.say('L03', 'Marine', 'Sergeant Hale', 'Their hatchery is burning. Finish the rest of the brood.', delivery='emotion: urgent')
    mid3 = m.say('L04', 'Marine', 'Sergeant Hale', 'Brood reinforcements are crawling out of the dunes. Hold your line.', delivery='emotion: grave')
    win = m.say('L05', 'Marine', 'Sergeant Hale', 'That is the last of them. The ridge is quiet again.', delivery='emotion: relieved')
    intro = m.cinematic('intro', [
        ('fade', 'in', 0.5),
        ('shot', 101.5, 101.5, 34.0, 45.0, 90.0, 0.1, 1.0),
        ('temp', 'overseer', 'Overseer', 2, 96.5, 96.5, 225.0, 80.5, 84.5),
        ('temp', 'broodlingA', 'Zergling', 2, 98.5, 104.5, 225.0, 92.5, 98.5),
        ('temp', 'broodlingB', 'Zergling', 2, 104.5, 98.5, 225.0, 98.5, 92.5),
        ('temp', 'roacher', 'Roach', 2, 106.5, 104.5, 225.0, 100.5, 98.5),
        ('say', line),
        ('move', 'overseer', 72.5, 76.5),
        ('attack', 'broodlingA', 78.5, 82.5),
        ('attack', 'roacher', 82.5, 80.5),
        ('shot', 64.0, 64.0, 30.0, 40.0, 100.0, 4.0, 0.5),
        ('temp', 'militia', 'Marine', 1, 62.5, 62.5, 45.0, 67.5, 67.5),
        ('attack', 'militia', 72.5, 70.5),
        ('shot', 26.5, 26.5, 28.0, 50.0, 90.0, 3.0, 0.5),
    ], home=(26.5, 26.5), role='intro')
    outro = m.cinematic('outro', [
        ('shot', 101.5, 101.5, 30.0, 45.0, 90.0, 0.1, 0.5),
        ('say', win),
        ('shot', 64.0, 64.0, 44.0, 50.0, 90.0, 3.0, 1.0),
    ], home=(26.5, 26.5), role='outro')
    m.mission_code('''
int vsf_objMain = c_invalidObjectiveId;
trigger vsf_trigCheck;
bool vsf_stage1 = false;
bool vsf_stage2 = false;
bool vsf_ended = false;
bool vsf_objArmed = false;
int vsf_structuresDestroyed = 0;

bool vsf_CheckEnd (bool testConds, bool runActions) {
    int theirs = UnitGroupCount(UnitGroup(null, 2, RegionEntireMap(), UnitFilter(1 << c_targetFilterStructure, 0, 0, 0), 0), c_unitCountAlive);
    if (vsf_ended) { return true; }
    if (!vsf_stage1 && UnitGroupCount(UnitGroup(null, 1, RegionCircle(Point(64.0, 64.0), 12.0), UnitFilter(0, 0, 0, 0), 0), c_unitCountAlive) > 0) {
        vsf_stage1 = true;
        %s
    }
    if (!vsf_stage2 && theirs <= 3) {
        vsf_stage2 = true;
        %s
        %s
    }
    if (vsf_objArmed && theirs == 0) {
        vsf_ended = true;
        ObjectiveSetState(vsf_objMain, c_objectiveStateCompleted);
        %s
        GameOver(1, c_gameOverVictory, true, true);
    }
    if (vsf_objArmed && UnitGroupCount(UnitGroup(null, 1, RegionEntireMap(), UnitFilter(1 << c_targetFilterStructure, 0, 0, 0), 0), c_unitCountAlive) == 0) {
        vsf_ended = true;
        GameOver(1, c_gameOverDefeat, true, true);
    }
    return true;
}

void vsf_MissionStart () {
    vsf_objMain = ObjectiveCreate(StringToText("Destroy the Ash Brood"), StringToText("Destroy every Zerg structure."), c_objectiveStateActive, true);
    vsf_objArmed = UnitGroupCount(UnitGroup(null, 2, RegionEntireMap(), UnitFilter(1 << c_targetFilterStructure, 0, 0, 0), 0), c_unitCountAlive) > 0;
    vsf_trigCheck = TriggerCreate("vsf_CheckEnd");
    TriggerAddEventTimePeriodic(vsf_trigCheck, 2.0, c_timeGame);
    %s
}''' % (mid1, mid2, mid3, outro, intro))
    m.easy_tier([2], share=0.3)
    m.set_loading_screen(title='Ash Ridge', tip='Gather resources, then cross the central hill with your army.',
                         body='A brood digs into the far ridge while the militia holds the ash road below.')
    return m

if __name__ == '__main__':
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'output', 'ash_ridge', 'AshRidge.SC2Map')
    print(make().build(out))
