#!/usr/bin/env python3
"""STRUCTURE-ONLY EXAMPLE (not a design to copy): a 1v1 ladder map on Redstone showing the LadderProject API -
rotational symmetry, high-ground mains with one ramp, naturals, 14 bases, a central hill, towers, rocks.
Build:  python3 tools/build.py examples/cinder_steps_ladder/build.py output/cinder_steps/CinderSteps.SC2Map"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools', 'lib'))
from sc2forge.ladder import LadderProject

def make():
    m = LadderProject('Cinder Steps (structure example)', 160, 160, tileset='MarSaraEx1', symmetry='rotational', seed=777, playable_margin=10)
    t = m.terrain; L, B, R, T = m.playable
    m.sym_level(('circle', 32, 32, 40), 2); m.sym_level(('circle', 26, 26, 16), 3); m.sym_ramp(37.5, 37.5, 4, 1.414)   # main ramp: 4 cells like Blizzard main ramps
    for ang in (5, 45, 85):                                # ramps from the terrace down to the low ground (templates must not overlap)
        import math
        m.sym_ramp(round(32 + 39.5 * math.cos(math.radians(ang)), 1), round(32 + 39.5 * math.sin(math.radians(ang)), 1), 4)
    m.sym_level(('circle', 110, 40, 14), 2); m.sym_ramp(100, 30, 7); m.sym_ramp(100, 50, 5)
    t.level(("circle", 80, 80, 10), 2); m.sym_ramp(73, 73, 7); m.sym_ramp(73, 87, 5)
    m.sym_level(t.blob(84, 52, 6, 0.3), 0)
    for r in (('rect', 0, 0, 160, B), ('rect', 0, T, 160, 160), ('rect', 0, 0, L, 160), ('rect', R, 0, 160, 160)): t.level(r, 0)
    t.roughen(0.3); t.noise_paint(2, 14, 0.5); t.noise_paint(4, 9, 0.62); m.sym_paint(('circle', 26, 26, 14), 3, 0.8)
    m.sym_start((24.5, 24.5), 'SW')
    m.sym_base((50.5, 24.5), 'SE'); m.sym_base((22.5, 56.5), 'NW'); m.sym_base((84.5, 21.5), 'SE')
    m.sym_base((110.5, 40.5), 'SE'); m.sym_base((60.5, 84.5), 'NW'); m.sym_base((20.5, 100.5), 'NW')
    m.sym_unit('XelNagaTower', 64, 98)
    m.shape_outline(inset=(4, 14), lobes=3)
    m.dress_edges(['RedstoneRockSpires', 'RedstoneRockSpiresNoBase', 'Rock', 'RockLarge', 'RedstonePlant', 'RedstoneTree', 'RockSmall', 'RedstoneFlameGeyser'])
    m.sym_doodads(['RedstoneRockSpires', 'RedstoneRockSpiresNoBase', 'Rock', 'RockLarge'], 1000, 'edges', min_dist=1.5)
    m.sym_doodads(['RedstoneLavafall', 'RedstoneFlameGeyser', 'RockGiant', 'RedstoneCurtain'], 600, 'low', min_dist=2.2)
    m.sym_doodads(['RedstonePlant', 'RedstoneTree', 'RockSmall'], 1000, 'open', min_dist=3.0)
    m.set_loading_screen(title='Cinder Steps', tip='Take the natural expansion near your start and scout the central area.')
    return m

if __name__ == '__main__':
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'output', 'cinder_steps', 'CinderSteps.SC2Map')
    print(make().build(out))
