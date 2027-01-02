#!/usr/bin/env python3
"""Self-test of the quality system itself. Exit 1 if any enforcement does not work.

1. agent setup: AGENTS.md short and complete, pointer files point to it
2. every map check FAILs on its known-bad mutation of the known-good fixture and the fixture passes all map checks
3. delivery checks FAIL on bad brief / self-review / exception / provenance fixtures and PASS on good ones
4. runners: run_all.py exits 1 on a bad map and 0 on the good one; deliver.py refuses a bad map and writes no ZIP
5. every example builds and passes all map checks; the not_example check rejects the example itself
6. repository checks (repo_clean, rules_traceability)
Fixtures are generated into a temp folder; no map file is committed."""
import os, sys, re, json, shutil, subprocess, tempfile, importlib.util, glob
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools')); sys.path.insert(0, os.path.join(ROOT, 'tools', 'checks')); sys.path.insert(0, os.path.join(ROOT, 'tools', 'lib'))
import checks as K
from sc2forge import provenance as PV
FX = os.path.join(ROOT, 'tests', 'fixtures')
results = []

def ok(cond, msg):
    results.append((bool(cond), msg)); print(('PASS ' if cond else 'FAIL ') + msg)

def load(path):
    spec = importlib.util.spec_from_file_location('m%d' % len(results), path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m

def fails(ctx_path, name):
    try: res = K.REGISTRY[name]['fn'](K.Ctx(ctx_path))
    except Exception as e: return True, 'crash %s' % e
    return any(s == 'FAIL' for s, _ in res), '; '.join(m for s, m in res if s == 'FAIL')[:120]

def sub(path, old, new, count=1):
    s = open(path, encoding='utf-8').read(); assert old in s, (path, old[:40]); open(path, 'w', encoding='utf-8').write(s.replace(old, new, count))

def rewrite(path, fn):
    t = open(path, encoding='utf-8').read(); open(path, 'w', encoding='utf-8').write(fn(t))

def ffmpeg_ogg(dst, src_args):
    subprocess.run(['ffmpeg', '-v', 'error', '-y'] + src_args + ['-ar', '22050', '-ac', '1', '-c:a', 'libvorbis', dst], check=True)

def _watr(name, rect):
    """A one-record t3Water (WATR header, 56-byte record: CWater id, rectangle floats at +40)."""
    import struct
    rec = name.encode('latin-1').ljust(16, b'\0') + b'\0' * 24 + struct.pack('<4f', *rect)
    return b'WATR' + struct.pack('<II', 110, 1) + b'\0' * 20 + rec

def _water(c, name, surface, self_closing=False):
    """t3Water over the least-relief walkable 16x16 block of the playable fixture plus a map WaterData that gives CWater
    name the surface surface(lowest cell, highest cell); self_closing puts a self-closing <CWater id="HavenCreep"/> in front (the entry
    the old regex parser read past, handing the next height to the wrong id)."""
    import numpy as np
    from sc2forge import reader as R_, analysis as A_
    m = R_.read_map(c); lv, hv = m.heightmap(); L, B, R, T = m.mapinfo()['playable']
    mean = (hv[:-1, :-1] + hv[1:, :-1] + hv[:-1, 1:] + hv[1:, 1:]) / 4; walk = A_.walkable(np.asarray(lv, int), hv)
    S = 16     # the walkable 16x16 block on the 8-cell grid with the least relief; surface(lo, hi) gets its lowest/highest cell
    flat, x, y = min((float(np.ptp(mean[y:y + S, x:x + S])), x, y) for y in range(-(-B // 8) * 8, T - S, 8) for x in range(-(-L // 8) * 8, R - S, 8)
                     if walk[y:y + S, x:x + S].all())
    blk = mean[y:y + S, x:x + S]; z = surface(float(blk.min()), float(blk.max()))
    open(os.path.join(c, 't3Water'), 'wb').write(_watr(name, (x, y, x + S, y + S)))
    gd = os.path.join(c, 'Base.SC2Data', 'GameData'); os.makedirs(gd, exist_ok=True)
    open(os.path.join(gd, 'WaterData.xml'), 'w').write('<?xml version="1.0" encoding="utf-8"?>\n<Catalog>\n    %s<CWater id="%s">\n        <State index="0"><Height value="%.3f"/></State>\n    </CWater>\n</Catalog>\n'
                                                       % ('<CWater id="HavenCreep"/>\n    ' if self_closing else '', name, z))
    return (x, y), z

def _computer_slot(manifest_text):
    """The scripted player claims to be an AI player (its MapInfo slot stays neutral): teams must fail."""
    d = json.loads(manifest_text)
    for p in d['players']:
        if p.get('scripted'): p['control'] = 'computer'
    return json.dumps(d)

def _mission_mut(c, name):
    """Mission layout mutations: rubble in the player main; a 5-cell gap across the main route (both measured by lanes)."""
    import struct, numpy as np
    from sc2forge import lanes, reader
    O = os.path.join(c, 'Objects'); man = json.load(open(os.path.join(c, 'StarSkillForge', 'manifest.json')))
    ps = sorted(man['players'], key=lambda p: p['id']); s1 = next(p['start'] for p in ps if p['control'] == 'user')
    if name == 'rubble':
        from scipy import ndimage as ndi
        rd0 = reader.read_map(c); lv0, hg0 = rd0.heightmap(); dm = ndi.distance_transform_edt(lanes.main_mask(np.asarray(lv0, int), hg0, s1))
        pts = [(x, y) for y, x in zip(*np.nonzero(dm > lanes.MAIN_DEPTH + 1.5))]; pts.sort(key=lambda q: (q[0] * 7 + q[1] * 13) % 31)   # spread, deterministic
        pick = [pts[i * max(1, len(pts) // 8)] for i in range(8)]
        sub(O, '</PlacedObjects>', ''.join('    <ObjectDoodad Id="%d" Position="%.1f,%.1f,8" Type="RockLarge"/>\n' % (123457000 + k, x + 0.5, y + 0.5)
                                            for k, (x, y) in enumerate(pick)) + '</PlacedObjects>'); return
    s2 = next(p['start'] for p in ps if p['control'] == 'computer')
    rd = reader.read_map(c); lv, hg = rd.heightmap(); res = [dict(type=m.group(2), x=float(m.group(1).split(',')[0]), y=float(m.group(1).split(',')[1]))
           for m in re.finditer(r'Position="([-\d.]+,[-\d.]+),[^"]*"[^>]*UnitType="([^"]*(?:MineralField|Geyser)[^"]*)"', open(O).read())]
    r = lanes.mission_route(lanes.walk_cells(lv, hg, res, rd.mapinfo()['playable']), s1, s2, end_r=12.0)
    from sc2forge import pathing as PT
    rl = PT.ramp_list(rd.terrain_xml()); mid = len(r['path']) // 2
    cand = [q for q in r['path'][len(r['path']) // 4: 3 * len(r['path']) // 4] if all(((q[0] - k['x']) ** 2 + (q[1] - k['y']) ** 2) ** 0.5 > 10 for k in rl)]
    x, y = min(cand, key=lambda q: abs(r['path'].index(q) - mid))
    hp = os.path.join(c, 't3HeightMap'); d = bytearray(open(hp, 'rb').read()); _, _, sx, sy = struct.unpack_from('<4sIII', d, 0)
    a = np.frombuffer(bytes(d[32:32 + 6 * sx * sy]), dtype='<u2').reshape(sy, sx, 3).copy()
    ux, uy = s2[0] - s1[0], s2[1] - s1[1]; n = (ux * ux + uy * uy) ** 0.5; ux, uy = ux / n, uy / n
    jj, ii = np.mgrid[0:sy, 0:sx]; along = (ii - x) * ux + (jj - y) * uy; across = -(ii - x) * uy + (jj - y) * ux
    a[:, :, 2][(np.abs(along) <= 3) & (np.abs(across) > 2.5)] = 0; d[32:32 + 6 * sx * sy] = a.tobytes(); open(hp, 'wb').write(bytes(d))

def _base_mutations(c):
    """name -> (check, function(dir)) known-bad mutations of the good component folder."""
    S = os.path.join(c, 'MapScript.galaxy'); O = os.path.join(c, 'Objects'); snd = glob.glob(os.path.join(c, 'Assets', 'Sounds', 'VSF', '*.ogg'))[0]
    def mineral_line(): return next(l for l in open(O) if 'MineralField' in l)
    def move_mineral(dx):
        l = mineral_line(); m = re.search(r'Position="([\d.]+),([\d.]+)', l)
        sub(O, l, l.replace(m.group(0), 'Position="%s,%s' % (float(m.group(1)) + dx if dx != 'edge' else 2.0, m.group(2))))
    def min_rule_heightmap():
        import struct, numpy as np
        hp = os.path.join(c, 't3HeightMap'); d = bytearray(open(hp, 'rb').read()); _, _, sx, sy = struct.unpack_from('<4sIII', d, 0)
        a = np.frombuffer(bytes(d[32:32 + 6 * sx * sy]), dtype='<u2').reshape(sy, sx, 3).copy(); lv = a[:, :, 2]
        lv[1::2, 0::2] = np.minimum(lv[:-1:2, 0::2], lv[2::2, 0::2]); lv[0::2, 1::2] = np.minimum(lv[0::2, :-1:2], lv[0::2, 2::2])
        lv[1::2, 1::2] = np.minimum(np.minimum(lv[:-1:2, :-1:2], lv[2::2, :-1:2]), np.minimum(lv[:-1:2, 2::2], lv[2::2, 2::2]))
        d[32:32 + 6 * sx * sy] = a.tobytes(); open(hp, 'wb').write(bytes(d))
    def ramp_height_above_level():
        # the Dustfall Relay v2 defect: a vertex beside a ramp keeps the low level but gets the high level's height
        import struct, numpy as np
        hp = os.path.join(c, 't3HeightMap'); d = bytearray(open(hp, 'rb').read()); _, _, sx, sy = struct.unpack_from('<4sIII', d, 0)
        t = open(os.path.join(c, 't3Terrain.xml')).read()
        qb = float(re.search(r'quantizeBias="([^"]+)"', t).group(1)); qs = float(re.search(r'quantizeScale="([^"]+)"', t).group(1))
        a = np.frombuffer(bytes(d[32:32 + 6 * sx * sy]), dtype='<u2').reshape(sy, sx, 3).copy(); lv = a[:, :, 2].astype(int)
        edge = (lv[1:-1, 1:-1] == 1) & (lv[1:-1, 2:] == 2)
        j, i = [int(v) + 1 for v in np.argwhere(edge)[0]]
        a[j, i, 1] = int(round((2.0 + qb) / qs))
        d[32:32 + 6 * sx * sy] = a.tobytes(); open(hp, 'wb').write(bytes(d))
    def cell_flags_half():
        # the old writer: only cells whose own corners differ carry bit 1, not the whole 2x2 cliff cell
        p2 = os.path.join(c, 't3CellFlags'); d = bytearray(open(p2, 'rb').read())
        import struct, numpy as np
        W, H = struct.unpack_from('<II', d, 24); f = np.frombuffer(bytes(d[32:32 + W * H]), np.uint8).reshape(H, W).copy()
        f[0::2, 0::2] &= 0xFE; f[1::2, 1::2] &= 0xFE
        d[32:32 + W * H] = f.tobytes(); open(p2, 'wb').write(bytes(d))
    def ramp_cells_all_flagged():
        # the old writer's effect on ramps: bit 0 on ramp cells beyond the side pieces (black staircases, Kessel's Rest)
        import struct, numpy as np
        p2 = os.path.join(c, 't3CellFlags'); d = bytearray(open(p2, 'rb').read())
        W, H = struct.unpack_from('<II', d, 24); f = np.frombuffer(bytes(d[32:32 + W * H]), np.uint8).reshape(H, W).copy()
        t = open(os.path.join(c, 't3Terrain.xml')).read(); cw = W // 2
        for i in [int(i) for i, ff in re.findall(r'<cc i="(\d+)" f="(\d+)"', t) if ff == '2']:
            cy, cx = divmod(i, cw); f[cy * 2:cy * 2 + 2, cx * 2:cx * 2 + 2] |= 1
        d[32:32 + W * H] = f.tobytes(); open(p2, 'wb').write(bytes(d))
    def vur_layer():
        import struct
        w, h = json.load(open(os.path.join(c, 'StarSkillForge', 'manifest.json')))['size']
        open(os.path.join(c, 'CellAttribute_Vur'), 'wb').write(struct.pack('<I', 0x8000) + b'\xff' * (w * h))
    def doodad_on_hall():
        hx, hy = json.load(open(os.path.join(c, 'StarSkillForge', 'manifest.json')))['bases'][1]['hall']
        sub(O, '</PlacedObjects>', '    <ObjectDoodad Id="123456790" Position="%.1f,%.1f,0" Type="RockSmall"/>\n</PlacedObjects>' % (hx + 1.0, hy - 1.0))
    def reverse_deps():
        p = os.path.join(c, 'DocumentInfo'); t = open(p).read(); v = re.findall(r'\s*<Value>bnet:[^<]*</Value>', t)
        open(p, 'w').write(t.replace(''.join(v), ''.join(reversed(v))))
    def island_patch():
        import struct, numpy as np
        hp = os.path.join(c, 't3HeightMap'); d = bytearray(open(hp, 'rb').read()); _, _, sx, sy = struct.unpack_from('<4sIII', d, 0)
        a = np.frombuffer(bytes(d[32:32 + 6 * sx * sy]), dtype='<u2').reshape(sy, sx, 3).copy(); lv = a[:, :, 2].astype(int)
        op = os.path.join(c, 'Objects'); o = open(op).read(); m = re.search(r'<ObjectUnit [^>]*Position="([-\d.]+),([-\d.]+),', o)
        for j in range(10, sy - 20, 2):
            for i in range(10, sx - 20, 2):
                if (lv[j:j + 13, i:i + 13] == lv[j, i]).all() and lv[j, i] >= 1:
                    lv2 = a[:, :, 2]; lv2[j:j + 13, i:i + 13] = 0; lv2[j + 2:j + 11, i + 2:i + 11] = lv[j, i]
                    d[32:32 + 6 * sx * sy] = a.tobytes(); open(hp, 'wb').write(bytes(d))
                    open(op, 'w').write(o[:m.start(1)] + '%d,%d' % (i + 6, j + 6) + o[m.end(2):]); return
        raise AssertionError('no flat patch for the island mutation')
    def ramp_moved_off():
        p = os.path.join(c, 't3Terrain.xml'); t = open(p).read()
        m = re.search(r'(mid="[^"]*c=\()([-\d.e+]+), ([-\d.e+]+)', t); assert m
        open(p, 'w').write(t[:m.start(2)] + '%e, %e' % (float(m.group(2)) + 20, float(m.group(3)) + 20) + t[m.end(3):])
    return {
        'unit inside a walled-off pocket': ('unreachable_ground', island_patch),
        'rampList entry with no walkable ramp': ('ramp_widths', ramp_moved_off),
        'unit outside playable': ('objects_in_playable', lambda: sub(O, re.search(r'<ObjectUnit [^>]*UnitType="Probe" Player="1"/>', open(O).read()).group(0),
                                  re.sub(r'Position="([\d.]+),[\d.]+', r'Position="\1,3.0', re.search(r'<ObjectUnit [^>]*UnitType="Probe" Player="1"/>', open(O).read()).group(0)))),
        'template CellAttribute_Vur': ('painted_layers', vur_layer),
        'min-rule cliff vertices': ('cliff_vertex_rule', min_rule_heightmap),
        'ramp vertex at high height, low level': ('cliff_cell_shapes', ramp_height_above_level),
        'ramp side piece off the measured offset (Rimegate LE)': ('ramp_template', lambda: rewrite(os.path.join(c, 't3Terrain.xml'), lambda t: re.sub(r'(leftLo="[^"]*c=\()([-\d.e+]+)', lambda m: m.group(1) + '%e' % (float(m.group(2)) - 1.0), t, count=1))),
        'cliff cells flagged on 2 of 4 cells (Rimegate LE)': ('cliff_cell_flags', cell_flags_half),
        'ramp cells flagged beyond the side pieces (Kessel\'s Rest)': ('ramp_cell_flags', ramp_cells_all_flagged),
        '64 block texture sets': ('terrain_tables', lambda: sub(os.path.join(c, 't3Terrain.xml'), re.search(r'<blockTextureSetList num="\d+">', open(os.path.join(c, 't3Terrain.xml')).read()).group(0), '<blockTextureSetList num="64">')),
        'reversed dependencies': ('dependencies', reverse_deps),
        'inhibitor zone on a hall spot': ('special_objects_clear', lambda: sub(O, '</PlacedObjects>', '    <ObjectUnit Id="123456791" Position="%.1f,%.1f,0" UnitType="InhibitorZoneMedium"/>\n</PlacedObjects>' % tuple(json.load(open(os.path.join(c, 'StarSkillForge', 'manifest.json')))['bases'][1]['hall']))),
        'guessed texture name': ('terrain_ids_verified', lambda: rewrite(os.path.join(c, 't3Terrain.xml'), lambda t: re.sub(r'(<texture i="1" name=")[^"]+"', r'\1ShakurasHextiles"', t))),
        'no starting minerals': ('start_resources', lambda: sub(S, 'c_playerPropMinerals, c_playerPropOperSetTo', 'c_playerPropTerrazine, c_playerPropOperSetTo')),
        'doodad on a hall spot': ('base_spots_clear', doodad_on_hall),
        'all doodads large': ('doodad_mix', lambda: rewrite(O, lambda t: re.sub(r'(<ObjectDoodad[^>]*Type=")[^"]*"', r'\1RockLarge"', t))),
        'missing .version file': ('editor_structure', lambda: os.remove(os.path.join(c, 'Objects.version'))),
        'resource with Player attribute': ('editor_structure', lambda: sub(O, mineral_line(), mineral_line().replace('UnitType=', 'Player="0" UnitType='))),
        'template name in header': ('template_leftovers', lambda: open(os.path.join(c, 'DocumentHeader'), 'ab').write(b'CombatGroup')),
        'logic only in MapScript': ('triggers_persist', lambda: sub(os.path.join(c, 'Triggers'), 'vsf_DifficultyDialog', 'vsf_Removed', 99)),
        'galaxy error': ('galaxy_script', lambda: sub(S, 'void vsf_MissionInit () {', 'void vsf_MissionInit () {\n    UnknownNative(1);')),
        'mineral outside playable': ('resources_playable', lambda: move_mineral('edge')),
        'doodad on geyser': ('geyser_clearance', lambda: sub(O, '</PlacedObjects>', '    <ObjectDoodad Id="123456789" Position="%s,0" Type="Rock"/>\n</PlacedObjects>' %
                                 re.search(r'Position="([\d.]+,[\d.]+),0"[^>]*UnitType="VespeneGeyser"', open(O).read()).group(1))),
        'mineral far from hall': ('base_layout', lambda: move_mineral(-5.0)),
        'empty quarter': ('empty_areas', lambda: rewrite(O, lambda t: re.sub(r'\s*<ObjectDoodad[^>]*/>', '', t))),
        'reward in objective text': ('objective_text', lambda: sub(S, 'Fixture objective.', 'Reward: 500 minerals.')),
        'no doodads': ('terrain_quality', lambda: rewrite(O, lambda t: re.sub(r'\s*<ObjectDoodad[^>]*/>', '', t))),
        'three difficulties': ('difficulty', lambda: sub(S, '"Brutal"', '"Insane"', 99)),
        'no AI started': ('ai_players', lambda: rewrite(S, lambda t: re.sub(r'\b(MeleeInitAI|CampaignInitAI)\(\);', '// none', t))),
        'silent voice': ('voice', lambda: ffmpeg_ogg(snd, ['-f', 'lavfi', '-i', 'anullsrc=r=22050:cl=mono', '-t', '6'])),
        'tone instead of voice': ('voice', lambda: ffmpeg_ogg(snd, ['-f', 'lavfi', '-i', 'sine=frequency=440:duration=6'])),
        'voice too short': ('voice', lambda: ffmpeg_ogg(snd, ['-i', snd + '.orig', '-t', '0.8'])),
        'no objective at start': ('briefing', lambda: sub(S, 'vsf_objMain = ObjectiveCreate', 'vsf_objMain = 0; //')),
        'dummy trigger': ('dummy_triggers', lambda: sub(S, 'void vsf_MissionStart () {', 'trigger vsf_dummy;\nbool vsf_Dummy (bool a, bool b) {\n    return true;\n}\nvoid vsf_MissionStart () {\n    vsf_dummy = TriggerCreate("vsf_Dummy");')),
        'padded waves': ('wave_padding', lambda: sub(S, 'void vsf_MissionStart () {', 'void vsf_MissionStart () {\n' + '    vsf_Wave(2, "Marine", 6, Point(70.0, 20.0), Point(22.0, 72.0));\n' * 4)),
        'guessed doodad id': ('object_ids', lambda: sub(O, '</PlacedObjects>', '    <ObjectDoodad Id="123456792" Position="40,40,0" Type="MarSaraRockGuessed"/>\n</PlacedObjects>')),
        'guessed upgrade id': ('tech_ids', lambda: sub(S, '"WarpGateResearch"', '"WarpGateResearchGuess"', 99)),
        'missing alliance pair': ('teams', lambda: rewrite(S, lambda t: re.sub(r'\n\s*vsf_Team\(1, 3, false\);', '', t))),
        'scripted player as computer slot': ('teams', lambda: rewrite(os.path.join(c, 'StarSkillForge', 'manifest.json'), _computer_slot)),
        'markup in subtitle': ('voice_delivery', lambda: sub(S, 'StringToText("This fixture line', 'StringToText("*This* fixture line', 99)),
        'line without delivery note': ('voice_delivery', lambda: sub(os.path.join(c, 'StarSkillForge', 'manifest.json'), '"delivery": "emotion: calm, pace: steady"', '"delivery": ""')),
        'barracks on the enemy town hall': ('building_placement', lambda: sub(O, '</PlacedObjects>', '    <ObjectUnit Id="123456793" Position="%.1f,%.1f,0" UnitType="Barracks" Player="2"/>\n</PlacedObjects>' % tuple(json.load(open(os.path.join(c, 'StarSkillForge', 'manifest.json')))['bases'][1]['hall']))),
        'rocks in the player main': ('mission_mains', lambda: _mission_mut(c, 'rubble')),
        'route narrowed to 5 cells': ('mission_routes', lambda: _mission_mut(c, 'narrow')),
        'counter never updated': ('live_counters', lambda: sub(S, '    vsf_CounterSet(0, 1);\n', '    // vsf_CounterSet(0, 1);\n')),
        'countdown expiry does nothing': ('timer_expiry', lambda: rewrite(S, lambda t: re.sub(r'(bool vsf_Expire_relief \([^)]*\) \{\n).*?(\n\})', r'\1    return true;\2', t, count=1, flags=re.S))),
        'smoke stack doodad with zero bounds (Kessel\'s Rest)': ('doodad_types', lambda: sub(O, '</PlacedObjects>', '    <ObjectDoodad Id="123456794" Position="40,40,0" Type="SmokeStack_Smoke_Constant_Lg"/>\n</PlacedObjects>')),
        'UI layout file in the map': ('ui_layout_refs', lambda: open(os.path.join(c, 'Base.SC2Data', 'UI_Custom.SC2Layout') if os.path.isdir(os.path.join(c, 'Base.SC2Data')) else os.path.join(c, 'Custom.SC2Layout'), 'w').write('<Desc/>')),
        'counter panel in the objectives corner (Kessel\'s Rest)': ('counter_placement', lambda: sub(S, 'DialogCreate(330, 56, c_anchorTop, 0, 70 + i * 60, true)', 'DialogCreate(330, 64, c_anchorTopLeft, 20, 250 + i * 70, true)')),
        'ice crystal formation on walkable ground (Hollin Reach v1, a word the old list missed)': ('walkthrough_rocks', lambda: sub(O, '</PlacedObjects>', '    <ObjectDoodad Id="123456796" Position="66.5,30.5,0" Scale="1.0,1.0,1.0" Type="IceWorldAmbientCrystals"/>\n</PlacedObjects>')),
        'rock without footprint on walkable ground (Kessel\'s Rest)': ('walkthrough_rocks', lambda: sub(O, '</PlacedObjects>', '    <ObjectDoodad Id="123456795" Position="66.5,30.5,0" Scale="1.4,1.4,1.4" Type="Rock_Cliff_Chunks"/>\n</PlacedObjects>')),
        'same two doodads sprinkled everywhere (Kessel\'s Rest)': ('doodad_variety', lambda: rewrite(O, lambda t: re.sub(r'(<ObjectDoodad[^>]*Type=")[^"]*"', lambda m, k=iter(range(10**6)): m.group(1) + ('MarSaraCrack' if next(k) % 2 else 'MarSaraDirtPileSmall') + '"', t))),
        'enemy hall boxed in by rocks (Kessel\'s Rest)': ('enemy_base_space', lambda: sub(O, '</PlacedObjects>', ''.join('    <ObjectDoodad Id="%d" Position="%.1f,%.1f,0" Type="RockLarge"/>\n' % (123458000 + k, hx + dx, hy + dy) for k, (dx, dy) in enumerate((dx, dy) for dx in range(-12, 13, 2) for dy in range(-12, 13, 2) if abs(dx) > 4 or abs(dy) > 4) for hx, hy in [tuple(json.load(open(os.path.join(c, 'StarSkillForge', 'manifest.json')))['bases'][1]['hall'])]) + '</PlacedObjects>')),
        'whole drop under one dropship (Kessel\'s Rest)': ('drop_loads', lambda: sub(S, 'int cap = vsf_ShipCap(ship);', 'int cap = 99;')),
        'army-sized drop call (Kessel\'s Rest)': ('drop_loads', lambda: sub(S, 'void vsf_MissionStart () {', 'void vsf_MissionStart () {\n    vsf_Drop(2, "Medivac", Point(70.0, 20.0), Point(30.0, 30.0), Point(22.0, 22.0), "Marine", 30, "Marauder", 12, "SiegeTank", 4, "Thor", 2);')),
        'silent upgrade reward (Kessel\'s Rest)': ('side_quests', lambda: sub(S, 'void vsf_MissionStart () {', 'bool vsf_OnReward (bool testConds, bool runActions) {\n    TechTreeUpgradeAddLevel(1, "TerranInfantryWeaponsLevel1", 1);\n    return true;\n}\nvoid vsf_MissionStart () {')),
        'side quest pinged without a marker (Kessel\'s Rest)': ('side_quests', lambda: sub(S, 'void vsf_MissionStart () {', 'bool vsf_OnSide (bool testConds, bool runActions) {\n    vsf_Ping(Point(60.0, 60.0), 6.0);\n    ObjectiveCreate(StringToText("Side"), StringToText("Side."), c_objectiveStateActive, false);\n    return true;\n}\nvoid vsf_MissionStart () {')),
        # liquid (GEN-WATER-01)
        'liquid of an unknown CWater': ('water_layer', lambda: open(os.path.join(c, 't3Water'), 'wb').write(_watr('NoSuchWater', (8, 8, 24, 24)))),
        'liquid rectangle off the 8-cell grid': ('water_layer', lambda: open(os.path.join(c, 't3Water'), 'wb').write(_watr('Tarsonis', (5, 8, 24, 24)))),
        'liquid record count that does not match the file': ('water_layer', lambda: open(os.path.join(c, 't3Water'), 'wb').write(_watr('Tarsonis', (8, 8, 24, 24))[:-8])),
        # rendered-water rule (playtest feedback: the old parser invented 19 % shallow water on Ephemeron)
        'invisible liquid (surface below the ground of its rectangle)': ('water_layer', lambda: _water(c, 'Tarsonis', lambda lo, hi: hi - 2.0)),
        'liquid surface that floods walkable ground (9.0 over the 8.0 floor, the Ephemeron misreading)': ('water_layer', lambda: _water(c, 'Tarsonis', lambda lo, hi: hi + 1.0)),
        'ping in the unplayable border': ('script_points', lambda: sub(S, 'vsf_Ping(Point(66.5, 30.5)', 'vsf_Ping(Point(2.0, 30.5)')),
        'custom unit without its unit actor': ('custom_content', lambda: rewrite(os.path.join(c, 'Base.SC2Data', 'GameData', 'ActorData.xml'), lambda t: re.sub(r'<CActorUnit id="VSF_FixtureWarden".*?</CActorUnit>', '', t, flags=re.S))),
        'actor model that does not exist': ('custom_content', lambda: sub(os.path.join(c, 'Base.SC2Data', 'GameData', 'ActorData.xml'), 'value="VSF_FixtureWardenModel"', 'value="VSF_NoSuchModel"')),
        'ability link that does not resolve': ('custom_content', lambda: sub(os.path.join(c, 'Base.SC2Data', 'GameData', 'UnitData.xml'), 'AbilArray Link="VSF_FixturePulseAbil"', 'AbilArray Link="VSF_NoSuchAbil"')),
        'button face without a CButton': ('custom_content', lambda: sub(os.path.join(c, 'Base.SC2Data', 'GameData', 'UnitData.xml'), 'Face="VSF_FixturePulseAbil"', 'Face="VSF_NoSuchButton"')),
        'custom button without a hotkey': ('custom_content', lambda: rewrite(os.path.join(c, 'enUS.SC2Data', 'LocalizedData', 'GameHotkeys.txt'), lambda t: '')),
        'custom button on a standard command key': ('custom_content', lambda: sub(os.path.join(c, 'enUS.SC2Data', 'LocalizedData', 'GameHotkeys.txt'), '=E', '=A')),
        'custom unit without a name string': ('custom_content', lambda: rewrite(os.path.join(c, 'enUS.SC2Data', 'LocalizedData', 'GameStrings.txt'), lambda t: re.sub(r'Unit/Name/VSF_FixtureWarden=[^\n]*\n', '', t))),
        'icon that is neither stock nor imported': ('custom_content', lambda: sub(os.path.join(c, 'Base.SC2Data', 'GameData', 'ButtonData.xml'), 'btn-ability-protoss-forcefield-color.dds', 'btn-made-up-icon.dds')),
        'energy ability on a unit without energy': ('custom_content', lambda: sub(os.path.join(c, 'Base.SC2Data', 'GameData', 'UnitData.xml'), 'parent="Sentry"', 'parent="Zealot"')),
        'effect link that does not resolve': ('custom_content', lambda: sub(os.path.join(c, 'Base.SC2Data', 'GameData', 'EffectData.xml'), 'Effect="VSF_FixturePulseHit"', 'Effect="VSF_NoSuchEffect"')),
        'removed ability slot holding another ability': ('custom_content', lambda: sub(os.path.join(c, 'Base.SC2Data', 'GameData', 'UnitData.xml'), 'AbilArray index="4" removed="1"', 'AbilArray index="5" removed="1"')),
        'removed ability slot the parent does not have': ('custom_content', lambda: sub(os.path.join(c, 'Base.SC2Data', 'GameData', 'UnitData.xml'), 'AbilArray index="4" removed="1"', 'AbilArray index="99" removed="1"')),
        'custom id equal to a stock id': ('custom_content', lambda: sub(os.path.join(c, 'Base.SC2Data', 'GameData', 'ModelData.xml'), 'id="VSF_FixtureWardenModel"', 'id="Stalker"')),
        'attachment without an attach site operation': ('custom_content', lambda: sub(os.path.join(c, 'Base.SC2Data', 'GameData', 'ActorData.xml'), '<HostSiteOps Ops="SOpAttachOverhead"/>', '')),
        'GameData that does not parse': ('custom_content', lambda: sub(os.path.join(c, 'Base.SC2Data', 'GameData', 'UnitData.xml'), '</Catalog>', '<CUnit id="VSF_Broken"></Catalog>')),
        # mission helpers (area buff loop, revive timer, tint): MIS-AREA-BUFF-01, MIS-REVIVE-01, GEN-ACTOR-01
        'area buff whose buff never fades': ('area_buffs', lambda: sub(os.path.join(c, 'Base.SC2Data', 'GameData', 'BehaviorData.xml'), '<Duration value="3"/>', '<Duration value="0"/>')),
        'area buff that lingers long after the unit left': ('area_buffs', lambda: sub(os.path.join(c, 'Base.SC2Data', 'GameData', 'BehaviorData.xml'), '<Duration value="3"/>', '<Duration value="9"/>')),
        'area buff faster than the 0.25 s loop': ('area_buffs', lambda: sub(S, '"VSF_FixtureSlow", 2, 1.00);', '"VSF_FixtureSlow", 2, 0.10);')),
        'area buff with a stock buff of unknown duration': ('area_buffs', lambda: sub(S, '"VSF_FixtureSlow", 2, 1.00);', '"Stimpack", 2, 1.00);')),
        'area buff loop that ignores a dead source': ('area_buffs', lambda: sub(S, 'if (!UnitIsAlive(vsf_abSource[i])) { vsf_abOn[i] = false; }', 'if (false) { vsf_abOn[i] = false; }')),
        'area buff declared but never started': ('area_buffs', lambda: rewrite(S, lambda t: re.sub(r'\n\s*vsf_AreaBuffStart\(0,[^;]*;', '', t))),
        'area buff without a name string': ('area_buffs', lambda: rewrite(os.path.join(c, 'enUS.SC2Data', 'LocalizedData', 'GameStrings.txt'), lambda t: re.sub(r'Behavior/Tooltip/VSF_FixtureSlow=[^\n]*\n', '', t))),
        'revive without an announcing line': ('revive_timers', lambda: rewrite(S, lambda t: re.sub(r'(bool vsf_Died_warden \([^)]*\) \{\n)\s*vsf_Say\([^;]*;', r'\1', t))),
        'revive whose expiry revives nothing': ('revive_timers', lambda: sub(S, 'vsf_ReviveNow(0);', 'vsf_Ping(Point(26.0, 62.0), 1.0);')),
        'revive never watched': ('revive_timers', lambda: rewrite(S, lambda t: re.sub(r'\n\s*vsf_ReviveWatch\(0,[^;]*;', '', t))),
        'revive runtime that creates no unit': ('revive_timers', lambda: sub(S, 'UnitCreate(1, vsf_rvType[i]', 'UnitGroupEmpty(1, vsf_rvType[i]')),
        'revive point outside the playable area': ('revive_timers', lambda: rewrite(os.path.join(c, 'StarSkillForge', 'manifest.json'), lambda t: t.replace('62.0\n', '2.0\n', 1))),
        'tint channel above 255': ('actor_messages', lambda: sub(S, ', 200, 120, 255);', ', 200, 120, 300);')),
        'tint helper that sends no actor message': ('actor_messages', lambda: sub(S, 'ActorScopeSend(ActorScopeFromUnit(u),', 'TextExpressionSetToken("x", "y",')),
        'malformed tint in custom actor data': ('actor_messages', lambda: sub(os.path.join(c, 'Base.SC2Data', 'GameData', 'ActorData.xml'), 'SetTintColor 120,200,255', 'SetTintColor 120;200')),
        'drop cargo unit of unknown size': ('drop_loads', lambda: sub(S, 'void vsf_MissionStart () {', 'void vsf_MissionStart () {\n    vsf_Drop(2, "Medivac", Point(70.0, 20.0), Point(30.0, 30.0), Point(22.0, 22.0), "Marine", 2, "Banshee", 1, "Marine", 0, "Marine", 0);')),
        'refinery placed off any geyser': ('building_placement', lambda: sub(O, '</PlacedObjects>', '    <ObjectUnit Id="123456794" Position="30.5,60.5,0" UnitType="Refinery" Player="2"/>\n</PlacedObjects>')),
        'hydralisk den on the enemy town hall': ('building_placement', lambda: sub(O, '</PlacedObjects>', '    <ObjectUnit Id="123456795" Position="%.1f,%.1f,0" UnitType="HydraliskDen" Player="2"/>\n</PlacedObjects>' % tuple(json.load(open(os.path.join(c, 'StarSkillForge', 'manifest.json')))['bases'][1]['hall']))),
        'overseers ignored as supply': ('start_supply', lambda: sub(O, '</PlacedObjects>', ''.join('    <ObjectUnit Id="%d" Position="30,6%d,0" UnitType="Overseer" Player="1"/>\n' % (900010 + i, i) for i in range(3)) + '</PlacedObjects>')),
        'too much start supply': ('start_supply', lambda: sub(O, '</PlacedObjects>', ''.join('    <ObjectUnit Id="%d" Position="30,6%d,0" UnitType="Pylon" Player="1"/>\n' % (900000 + i, i) for i in range(3)) + '</PlacedObjects>')),
    }

NB_REASON = 'an infiltration with a hero squad and no production: the pack was cut off from the swarm on purpose'
def _strip_bases(c, keep_halls):
    """Remove every resource (and, unless keep_halls, every town hall and worker) from the Objects file."""
    import checks as _K
    kill = r'MineralField|Geyser' + ('' if keep_halls else '|' + '|'.join(_K.NO_BASE_HALLS + _K.NO_BASE_WORKERS))
    rewrite(os.path.join(c, 'Objects'), lambda t: re.sub(r'\n\s*<ObjectUnit[^>]*UnitType="(?:%s)\w*"[^>]*?(?:/>|>.*?</ObjectUnit>)' % kill, '', t, flags=re.S))
def _nobase_mutations(c):
    """NO_BASE mode of base_layout (2026-12-09): enabled only by a brief line with a real reason, never on a map whose
    player still has a base; selftest main() also checks that a real no-base map with the line passes."""
    brief = lambda txt: open(os.path.join(os.path.dirname(os.path.abspath(c)), 'Design_Brief.md'), 'w', encoding='utf-8').write(txt)
    return {
        'no-base map without a NO_BASE line': ('base_layout', lambda: _strip_bases(c, False)),
        'NO_BASE claimed while the player keeps a town hall': ('base_layout', lambda: (_strip_bases(c, True), brief('NO_BASE: ' + NB_REASON + '\n'))),
        'NO_BASE with a short reason': ('base_layout', lambda: (_strip_bases(c, False), brief('NO_BASE: no base\n'))),
        'alarm network whose handler is missing and whose radius has no ring': ('stealth_rules', lambda: _add_alarm(c)),
        'START_RESOURCES 0/0 on a map with a base': ('start_resources', lambda: (_zero_minerals(c), brief('START_RESOURCES: 0/0 :: the pack was cut off and has nothing to spend anywhere on this map\n'))),
        'START_RESOURCES 0/0 with a short reason': ('start_resources', lambda: (_zero_minerals(c), _strip_bases(c, False), brief('NO_BASE: ' + NB_REASON + '\nSTART_RESOURCES: 0/0 :: none\n'))),
        'voice lines in the Voice sound category (muted in cinematics, Hollin Reach v1 intro)': ('voice', lambda: rewrite(os.path.join(c, 'Base.SC2Data', 'GameData', 'SoundData.xml'), lambda t: t.replace('<Category value="Dialogue"/>', '<Category value="Voice"/>'))),
        'four stacked exceptions (NO_BASE, START_RESOURCES 0/0 and two _OK lines)': ('exceptions', lambda: brief('NO_BASE: ' + NB_REASON + '\nSTART_RESOURCES: 0/0 :: the pack has no workers and nothing on this map to spend minerals on\nMIS-AI-01_OK: every enemy here is scripted with patrols and guard posts only\nGEN-RES-02_OK: the single survey cut is a story landmark and never mined by anyone\n')),
        'no computer player and a short MIS-AI-01_OK': ('ai_players', lambda: (_no_computer(c), brief('MIS-AI-01_OK: scripted\n'))),
    }
def _stray_cut(c):
    p = os.path.join(c, 'StarSkillForge', 'manifest.json'); d = json.load(open(p))
    cm = [x for x in d.get('cinematics', []) if x.get('role') == 'intro'][0]
    cm['shot_list'] = [[40, 40, 1.0, 2.0, 0], [90, 90, 0.4, 0.4, 1], [41, 41, 0.4, 2.0, 1]]
    json.dump(d, open(p, 'w'))
def _zero_minerals(c):
    rewrite(os.path.join(c, 'MapScript.galaxy'), lambda t: re.sub(r'(c_playerPropMinerals, c_playerPropOperSetTo, )\d+', r'\g<1>0', t))
def _no_computer(c):
    import struct
    p = os.path.join(c, 'MapInfo'); b = open(p, 'rb').read()
    from sc2forge import mapinfo as MI
    d = MI.parse(b)
    for pl in d['players']:
        if pl.get('control') == 2: pl['control'] = 3
    open(p, 'wb').write(MI.write(d))
def _alarm_runtime(c, drop):
    """A complete, fair alarm network (handler counts and pings, no radius without ring) whose sensor test lacks `drop`."""
    from sc2forge import stealth
    code = stealth.GALAXY; assert drop in code; code = code.replace(drop, '')
    code += 'bool vsf_OnAlarmT (bool testConds, bool runActions) {\n    vsf_CounterSet(0, 1);\n    vsf_Ping(vsf_alPoint, 4.0);\n    return true;\n}\n'
    rewrite(os.path.join(c, 'MapScript.galaxy'), lambda t: t + code)
    p = os.path.join(c, 'StarSkillForge', 'manifest.json'); d = json.load(open(p))
    d['alarm'] = dict(target=1, sensors=1, watchers=0, detectors=0, on_alarm='vsf_OnAlarmT', on_call='', cap='3',
                      consequence='the logs burn when the third alarm sounds', radii=[])
    json.dump(d, open(p, 'w'))

def _add_alarm(c):
    p = os.path.join(c, 'StarSkillForge', 'manifest.json'); d = json.load(open(p))
    d['alarm'] = dict(target=1, sensors=1, watchers=0, detectors=0, on_alarm='vsf_OnAlarmMissing', on_call='', cap='3',
                      consequence='the logs burn when the third alarm sounds', radii=[8.0])
    json.dump(d, open(p, 'w'))

def mutations(c):
    """All map mutations: the base set plus the story/outline/edge/backing set (2026-12-09)."""
    d = _base_mutations(c); d.update(_story_edge_mutations(c)); d.update(_nobase_mutations(c))
    d.update(__import__('selftest_units').mutations(c, sub, rewrite))   # unit data, start setup, stacks (tools/selftest_units.py)
    d.update(__import__('selftest_hero').mutations(c, sub, rewrite))    # hero, infiltration and cave missions (tools/selftest_hero.py)
    d.update(__import__('selftest_tech').mutations(c, sub, rewrite))    # tech per mission and chapter (tools/selftest_tech.py)
    d.update(__import__('selftest_ai').mutations(c, sub, rewrite))    # custom AI permissions, logging, defense and attacks
    d.update(__import__('selftest_ai_timed_life').mutations(c, sub, rewrite))   # timed-life AI spawns
    d.update(__import__('selftest_loading').mutations(c, sub, rewrite))   # loading screens
    d.update(__import__('selftest_unit_content').mutations(c, sub, rewrite))
    d.update(__import__('selftest_display_morph').mutations(c, sub, rewrite))
    d.update(__import__('selftest_morph_unlocks').mutations(c, sub, rewrite))
    d.update(__import__('selftest_attack_sound').mutations(c, sub, rewrite))    # GEN-SOUND-01 silent custom attacks
    d.update(__import__('selftest_unittest_display').mutations(c, sub, rewrite))  # GEN-TEST-09 unit test display
    d.update(__import__('selftest_attachment_return').mutations(c, sub, rewrite))  # attachments and return buttons
    d.update(__import__('selftest_unittest_parallel').mutations(c, sub, rewrite))  # GEN-TEST-10 parallel unit test cells
    d.update(__import__('selftest_ai_liveness').mutations(c, sub, rewrite))    # GEN-AI-26 AI attack liveness
    d.update(__import__('selftest_visual_fixtures').mutations(c, sub, rewrite))
    d.update(__import__('selftest_upgrade_icons').mutations(c, sub, rewrite))  # GEN-UPGRADE-01 weapon and armor upgrade icons
    d.update(__import__('selftest_missiles').mutations(c, sub, rewrite))  # GEN-MISSILE-01 projectile data
    d.update(__import__('selftest_ability_requirements').mutations(c, sub, rewrite))  # GEN-CLONE-01 inherited ability requirements
    d.update(__import__('selftest_ability_commands').mutations(c, sub, rewrite))  # GEN-MOD-16 ability command indices
    d.update(__import__('selftest_unit_models_main').mutations(c, sub, rewrite))  # GEN-PORTRAIT-01 imported unit models
    d.update(__import__('selftest_selfcontained').mutations(c, sub, rewrite))  # GEN-PKG-01 self-contained deliveries
    d.update(__import__('selftest_range_indicators').mutations(c, sub, rewrite))  # GEN-RANGE-01 range indicators
    d.update(__import__('selftest_custom_assets').mutations(c, sub, rewrite))  # GEN-ASSET-01 own assets of custom units
    d.update(__import__('selftest_command_cards').mutations(c, sub, rewrite))  # GEN-UI-02 command cards per player
    d.update(__import__('selftest_producible').mutations(c, sub, rewrite))  # GEN-PROD-01 production through command cards
    d.update(__import__('selftest_safety').mutations(c, sub, rewrite))  # speakers, talk anim, rescues, repair sites, stats, power, remake areas
    d.update(__import__('selftest_asset_reuse').mutations(c))  # MIS-CUSTOM-08 shield attach
    d.update(__import__('selftest_regression_mutations').mutations(c, sub, rewrite))  # opening, mission, terrain and ability-gate checks
    return d

def _terrain_arrays(c):
    import struct, numpy as np
    hp = os.path.join(c, 't3HeightMap'); d = bytearray(open(hp, 'rb').read()); _, _, sx, sy = struct.unpack_from('<4sIII', d, 0)
    a = np.frombuffer(bytes(d[32:32 + 6 * sx * sy]), dtype='<u2').reshape(sy, sx, 3).copy()
    def save(): d[32:32 + 6 * sx * sy] = a.tobytes(); open(hp, 'wb').write(bytes(d))
    t = open(os.path.join(c, 't3Terrain.xml')).read()
    return a, save, sx, sy, float(re.search(r'quantizeBias="([^"]+)"', t).group(1)), float(re.search(r'quantizeScale="([^"]+)"', t).group(1))

def _story_edge_mutations(c):
    S = os.path.join(c, 'MapScript.galaxy'); O = os.path.join(c, 'Objects')
    man = os.path.join(c, 'StarSkillForge', 'manifest.json')
    def playable():
        from sc2forge import reader
        return [int(v) for v in reader.read_map(c).mapinfo()['playable']]
    def rectangle_outline():
        # replace every cliff cell by a plain rectangular frame just inside the map border (a box outline)
        p = os.path.join(c, 't3Terrain.xml'); t = open(p).read(); dm = re.search(r'<heightMap[^>]*dim="(\d+) (\d+)', t)
        cw, ch = (int(dm.group(1)) - 1) // 2, (int(dm.group(2)) - 1) // 2
        cells = [(y, x) for y in range(ch) for x in range(cw) if x < 6 or y < 6 or x >= cw - 6 or y >= ch - 6]
        t = re.sub(r'\s*<cc [^>]*/>', '', t); frame = ''.join('<cc i="%d" f="1" cid="0" cvar="0"/>' % (y * cw + x) for y, x in cells)
        i = t.index('</cliffCellList>') if '</cliffCellList>' in t else None
        assert i is not None, 'no cliffCellList'
        open(p, 'w').write(t[:i] + frame + t[i:])
    def flat_bare_outside():
        import numpy as np
        a, save, sx, sy, qb, qs = _terrain_arrays(c); L, B, R, T = playable(); jj, ii = np.mgrid[0:sy, 0:sx]
        out = (ii < L) | (ii > R) | (jj < B) | (jj > T); a[:, :, 0][out] = int(round((8.0 + qb) / qs)); save()
        def drop(t):
            def keep(m):
                x, y = [float(v) for v in re.search(r'Position="([-\d.]+),([-\d.]+)', m.group(0)).groups()]
                return m.group(0) if L <= x <= R and B <= y <= T else ''
            return re.sub(r'[ \t]*<ObjectDoodad [^>]*/>\n?', keep, t)
        rewrite(O, drop)
    def one_type_outside():
        L, B, R, T = playable()
        def f(t):
            def sw(m):
                x, y = [float(v) for v in re.search(r'Position="([-\d.]+),([-\d.]+)', m.group(0)).groups()]
                return m.group(0) if L <= x <= R and B <= y <= T else re.sub(r'Type="[^"]*"', 'Type="AgriaTree"', m.group(0))
            return re.sub(r'<ObjectDoodad [^>]*/>', sw, t)
        rewrite(O, f)
    def open_ground_minerals():
        import numpy as np
        a, save, sx, sy, qb, qs = _terrain_arrays(c); lv = a[:, :, 2]
        a[:, :, 1][lv != 1] = int(round((0.0 + qb) / qs)); a[:, :, 0][:] = int(round((8.0 + qb) / qs)); lv[lv >= 0] = 1; save()
    def geyser0():
        return json.load(open(man))['bases'][0]['geysers'][0]
    def geyser_flagged_cell():
        # a cliff edge touching the 3x3 extractor grid: one cell of the footprint carries the cliff flag (red placement grid)
        import struct, numpy as np
        gx, gy = geyser0(); p = os.path.join(c, 't3CellFlags'); d = bytearray(open(p, 'rb').read()); W, H = struct.unpack_from('<II', d, 24)
        f = np.frombuffer(bytes(d[32:32 + W * H]), np.uint8).reshape(H, W).copy(); f[int(gy) + 1, int(gx) + 1] |= 1; d[32:32 + W * H] = f.tobytes(); open(p, 'wb').write(bytes(d))
    def geyser_vertex_off_level():
        a, save, sx, sy, qb, qs = _terrain_arrays(c); gx, gy = geyser0(); a[int(gy) + 2, int(gx) + 2, 2] = 0; save()
    return {
        'geyser grid touching a cliff cell (Molt, Kessel\'s Rest)': ('base_spots_clear', geyser_flagged_cell),
        'geyser footprint vertex on another level': ('base_spots_clear', geyser_vertex_off_level),
        'no intro cinematic (Brood War style opening)': ('story_delivery', lambda: sub(S, 'vsf_PlayCinematic_intro();', '')),
        'mission start deferred into separate trigger thread': ('story_delivery', lambda: sub(S, '    vsf_MissionStart();', '    TriggerExecute(TriggerCreate("vsf_StartMissionTrig"), true, false);')),
        'no outro before the victory': ('story_delivery', lambda: sub(S, 'vsf_PlayCinematic_outro();', '')),
        'stray camera cut in a cinematic (Hollin Reach v1: 0.8 s away and back before the worm died)': ('story_delivery', lambda: _stray_cut(c)),
        'alarm sensor without line of sight (Hollin Reach v1: alarms through walls)': ('stealth_rules', lambda: _alarm_runtime(c, '        if (!vsf_AlarmLos(UnitGetPosition(vsf_alUnit[i]), p)) { continue; }\n')),
        'alarm sensor sees disguised Changelings (Hollin Reach v1)': ('stealth_rules', lambda: _alarm_runtime(c, '        if (vsf_AlarmDisguised(t)) { continue; }\n')),
        'reactive line without cooldown (Hollin Reach v1: "Contact on the station!" twice)': ('voice', lambda: sub(S, '        if (soundId == vsf_sayLastId && GameGetMissionTime() - vsf_sayLastAt < vsf_sayCooldown) { return; }\n', '')),
        'cinematic that cannot be skipped': ('story_delivery', lambda: sub(S, '    TriggerSkippableBegin(PlayerGroupAll(), 0, null, true, false);\n', '', 2)),
        'letterbox never switched off after a cinematic': ('story_delivery', lambda: sub(S, 'libNtve_gf_CinematicMode(false, PlayerGroupAll(), 1.0);', '')),
        'plain rectangle as playable outline (Molt)': ('playable_outline', rectangle_outline),
        'flat bare band outside the bounds (Molt)': ('oob_terrain', flat_bare_outside),
        'one doodad type everywhere outside the bounds': ('edge_doodads', one_type_outside),
        'mineral lines in open ground (Molt)': ('mineral_backing', open_ground_minerals),
        'timer read without null guard (Molt vsf_OnWatch)': ('timer_guards', lambda: sub(S, '    if (t == null) { return -1.0; }\n    return TimerGetRemaining(t);', '    return TimerGetRemaining(t);')),
        'watch polls a countdown timer directly': ('timer_guards', lambda: sub(S, 'void vsf_MissionStart () {', 'bool vsf_OnPoll (bool testConds, bool runActions) {\n    if (TimerGetRemaining(vsf_cdTimer[0]) < 10.0) { return true; }\n    return true;\n}\nvoid vsf_MissionStart () {')),
    }

def ladder_mutations(c):
    """name -> (check, function) known-bad mutations of the ladder example (cinder_steps_ladder) component folder."""
    import struct, numpy as np
    O = os.path.join(c, 'Objects'); hp = os.path.join(c, 't3HeightMap')
    def starts():
        return [tuple(float(v) for v in m.groups()) for m in re.finditer(r'<ObjectPoint [^>]*Position="([-\d.]+),([-\d.]+),[^"]*"[^>]*Type="StartLoc"', open(O).read())]
    def heights():
        d = bytearray(open(hp, 'rb').read()); _, _, sx, sy = struct.unpack_from('<4sIII', d, 0)
        return d, sx, sy, np.frombuffer(bytes(d[32:32 + 6 * sx * sy]), dtype='<u2').reshape(sy, sx, 3).copy()
    def save(d, sx, sy, a):
        d[32:32 + 6 * sx * sy] = a.tobytes(); open(hp, 'wb').write(bytes(d))
    def main_rubble():
        # the Rimegate LE defect: bricks, stones and spires strewn over the main's build space
        x, y = starts()[0]
        objs = ''.join('    <ObjectDoodad Id="%d" Position="%.1f,%.1f,0" Type="Slayn_Stone_Bricks"/>\n' % (123457000 + i, x + dx, y + dy)
                       for i, (dx, dy) in enumerate(((5, 0), (-5, 0), (0, 5), (0, -5), (4, 4), (-4, -4))))
        sub(O, '</PlacedObjects>', objs + '</PlacedObjects>')
    def narrow_lanes():
        # the Rimegate LE defect: the only way across the middle is a 5-cell lane
        from sc2forge import lanes, reader
        rd = reader.read_map(c); lv, hg = rd.heightmap(); s1, s2 = lanes.farthest_starts(starts())
        res = [dict(type=m.group(2), x=float(m.group(1).split(',')[0]), y=float(m.group(1).split(',')[1]))
               for m in re.finditer(r'Position="([-\d.]+,[-\d.]+),[^"]*"[^>]*UnitType="([^"]*(?:MineralField|Geyser)[^"]*)"', open(O).read())]
        r = max(lanes.central_routes(lanes.walk_cells(lv, hg, res, rd.mapinfo()['playable']), s1, s2), key=lambda q: q['min'])
        d, sx, sy, a = heights(); ux, uy = s2[0] - s1[0], s2[1] - s1[1]; n = (ux * ux + uy * uy) ** 0.5; ux, uy = ux / n, uy / n
        jj, ii = np.mgrid[0:sy, 0:sx]; along = (ii - r['x']) * ux + (jj - r['y']) * uy; across = -(ii - r['x']) * uy + (jj - r['y']) * ux
        a[:, :, 2][(np.abs(along) <= 3) & (np.abs(across) > 2.5)] = 0; save(d, sx, sy, a)
    def bare_pit():
        # a void hole in open ground with no doodad within 5 cells (black hole on the minimap). The example is
        # densely decorated, so the few placed doodads near the chosen spot are removed from this test copy.
        from sc2forge import reader
        d, sx, sy, a = heights(); lv = a[:, :, 2]
        L, B, R, T = reader.read_map(c).mapinfo()['playable']
        els = list(re.finditer(r'\s*<ObjectDoodad [^>]*Position="([-\d.]+),([-\d.]+),[^>]*/>', open(O).read()))
        dd = [(float(m.group(1)), float(m.group(2))) for m in els]
        for j in range(int(B) + 16, int(T) - 16, 2):
            for i in range(int(L) + 16, int(R) - 16, 2):
                near = [m for m, (x, y) in zip(els, dd) if abs(x - i) <= 6 and abs(y - j) <= 6]
                if lv[j, i] >= 1 and (lv[j - 7:j + 8, i - 7:i + 8] == lv[j, i]).all() and len(near) <= 12:
                    lv[j - 1:j + 2, i - 1:i + 2] = 0; save(d, sx, sy, a)
                    o = open(O).read()
                    for m in sorted(near, key=lambda m: m.start(), reverse=True): o = o[:m.start()] + o[m.end():]
                    open(O, 'w').write(o); return
        raise AssertionError('no open spot for the bare pit mutation')
    return {
        **__import__('selftest_loading').ladder_mutations(c),
        'ladder map denies a unit (ranked maps use full tech)': ('ranked_full_tech', lambda: open(os.path.join(c, 'MapScript.galaxy'), 'a', encoding='utf-8').write('\nvoid vsf_TestTech () { TechTreeUnitAllow(1, "Marine", false); }\n')),
        'solid doodads in the main build space (Rimegate LE)': ('main_restraint', main_rubble),
        'central routes narrowed to one 5-cell lane (Rimegate LE)': ('central_routes', narrow_lanes),
        'bare void pit in open ground': ('outline_shape', bare_pit),
    }

def main():
    # 1. agent setup
    ag = open(os.path.join(ROOT, 'AGENTS.md'), encoding='utf-8').read()
    ok(len(ag.splitlines()) <= 120, 'AGENTS.md is short (%d lines)' % len(ag.splitlines()))
    for k in ('tools/deliver.py', 'tools/checks/run_all.py', 'Design_Brief', 'Self_Review', 'provenance', 'docs/checklists'):
        ok(k in ag, 'AGENTS.md names %s' % k)
    for p in ('CLAUDE.md', 'GEMINI.md', '.cursor/rules/starskillforge.mdc', '.github/copilot-instructions.md'):
        f = os.path.join(ROOT, p); ok(os.path.exists(f) and 'AGENTS.md' in open(f).read(), '%s points to AGENTS.md' % p)
    tmp = tempfile.mkdtemp(prefix='vsf_selftest_')
    try:
        good = os.path.join(tmp, 'good', 'Fixture.SC2Map')
        load(os.path.join(FX, 'good_mission.py')).make().build(good); PV.record_build(good, 'tests/fixtures/good_mission.py')
        with open(os.path.join(os.path.dirname(good), 'Design_Note.md'), 'w', encoding='utf-8') as fh:
            fh.write('PRODUCE_OK: VSF_FixtureWarden :: single preplaced story unit that revives after death; the player cannot train another' + chr(10))
            fh.write('AI_CASTER_OK: VSF_FixtureWarden :: unique preplaced player-controlled story unit; the enemy trains only Marines and never has this unit' + chr(10))
        with open(os.path.join(os.path.dirname(good), 'Design_Brief.md'), 'w', encoding='utf-8') as fh:
            fh.write('CUSTOM_PURPOSE: VSF_FixtureWarden :: guards the fixture objective :: preplaced story unit the player protects' + chr(10)
                     + 'QUALITY_COMPARISON: VSF_FixtureWarden vs Sentry side by side' + chr(10)
                     + 'ANIMATION_AUDIT: VSF_FixtureWarden idle movement attack audited by role' + chr(10)
                     + 'LOADING_ART: new generated art for this mission :: fixture warden :: composition/colors distinct from the previous chapter: first fixture chapter' + chr(10)
                     + 'MODEL_PROVENANCE: VSF_FixtureWarden :: new :: composed Sentry fragments :: silhouette differs from sibling and previous custom objects' + chr(10)
                     + 'PREVIOUS_MISSION_BRIEF: none (first chapter)' + chr(10)
                     + 'SKETCH_CHOICE: existing :: existing fixture map; testing delivery of the current fixture' + chr(10)
                     + 'PLACES: northern grove; southern raider camp; central basin; eastern meadow; western ridge' + chr(10)
                     + 'SPEAKERS: Fixture Speaker :: race=protoss :: faction=nerazim :: importance=major :: portrait=DarkTemplar :: intro=briefing:the fixture speaker opens the briefing and names the basin :: age=adult :: role=basin commander :: fx=protoss' + chr(10)
                     + 'MAP_SIZE: 96x96' + chr(10)
                     + 'ESTIMATED_DURATION: 22-28 min' + chr(10)
                     + 'DURATION_EVIDENCE: route_units=540 objective_speed=1.0 travel_min=9 event_min=6 combat_min=9' + chr(10)
                     + 'ABILITY_EVENTS: VSF_FixturePulseAbil :: slows raiders at the choke; FixtureWaves marker=vsf_FixtureWave :: timed raids pressure the base; HoldObjective marker=ObjectiveCreate :: survive objective structures the mission' + chr(10))
        comp = good[:-len('.SC2Map')] + '_components'
        rows = [r for r in __import__('run_all').run(good, ('map',))]
        bad = [r for r in rows if r['status'] == 'FAIL']
        ok(not bad, 'known-good fixture passes every map check (%s)' % '; '.join(r['check'] + ': ' + r['msg'] for r in bad)[:200])
        # 2. mutations
        for name, (chk, fn) in mutations(comp).items():
            d = os.path.join(tmp, 'mut', re.sub(r'\W+', '_', name)); shutil.copytree(comp, d)
            for o in glob.glob(os.path.join(d, 'Assets', 'Sounds', 'VSF', '*.ogg')): shutil.copy(o, o + '.orig')
            m = mutations(d)[name][1]; m()
            if name.startswith('WARN: '):
                res = K.REGISTRY[chk]['fn'](K.Ctx(d)); ok(any(st == 'WARN' for st, _ in res) and not any(st == 'FAIL' for st, _ in res), 'check %s warns on "%s"' % (chk, name))
                if chk == 'main_base_resources':
                    open(os.path.join(os.path.dirname(d), 'Design_Brief.md'), 'a', encoding='utf-8').write('\nMAIN_BASE_RESOURCES: heavy gas economy supports an air-focused tech mission\n')
                    res_ok = K.REGISTRY[chk]['fn'](K.Ctx(d)); ok(not any(st in ('WARN', 'FAIL') for st, _ in res_ok), 'check main_base_resources passes when MAIN_BASE_RESOURCES is documented')
            else:
                f, why = fails(d, chk); ok(f, 'check %s fails on "%s"' % (chk, name))
            stray = os.path.join(tmp, 'mut', 'Design_Brief.md')   # a mutation may write a brief beside its map; never leak it into the next one
            if os.path.exists(stray): os.remove(stray)
            stray_note = os.path.join(tmp, 'mut', 'Design_Note.md')
            if os.path.exists(stray_note): os.remove(stray_note)
        __import__('selftest_ai').run_tests(ok)
        __import__('selftest_ai_timed_life').run_tests(ok)
        __import__('selftest_unit_content').run_tests(ok)
        __import__('selftest_display_morph').run_tests(ok)
        __import__('selftest_morph_unlocks').run_tests(ok)
        __import__('selftest_unittest_coverage').run_tests(ok)
        __import__('selftest_unittest_display').run_tests(ok)
        __import__('selftest_attachment_return').run_tests(ok)
        __import__('selftest_unittest_parallel').run_tests(ok)
        __import__('selftest_ai_liveness').run_tests(ok)
        __import__('selftest_attack_sound').run_tests(ok)
        __import__('selftest_upgrade_icons').run_tests(ok)
        __import__('selftest_custom_assets').run_tests(ok)  # GEN-ASSET-01 and related UI and upgrade checks
        __import__('selftest_safety').run_tests(ok)  # speaker registry (MIS-VOICE-06)
        __import__('selftest_missiles').run_tests(ok)
        __import__('selftest_ability_requirements').run_tests(ok)
        __import__('selftest_ability_commands').run_tests(ok)
        __import__('selftest_producible').run_tests(ok)
        __import__('selftest_model_usage').run_tests(ok)
        __import__('selftest_selfcontained').run_tests(ok)
        __import__('selftest_proven_workflows').run_tests(ok)
        __import__('selftest_portrait_loop').run_tests(ok)
        __import__('selftest_command_cards').run_tests(ok)
        __import__('selftest_stock_cards').run_tests(ok)  # stock command-card table from the clean layers
        __import__('selftest_asset_reuse').run_tests(ok)  # MIS-SD-05, MIS-CUSTOM-07/08/09 fresh-or-justified reuse, shield attach, target attach volumes
        __import__('selftest_fog').run_tests(ok)  # MIS-FOG-01 campaign black-mask fog, black opening
        # 2a. NO_BASE mode accepts a real no-base mission (brief line with a reason, no player hall or worker)
        nbd = os.path.join(tmp, 'nobase', 'comp'); shutil.copytree(comp, nbd); _strip_bases(nbd, False)
        open(os.path.join(tmp, 'nobase', 'Design_Brief.md'), 'w', encoding='utf-8').write('NO_BASE: ' + NB_REASON + '\n')
        f, why = fails(nbd, 'base_layout'); ok(not f, 'check base_layout accepts a no-base mission with a NO_BASE reason %s' % why)
        # 2a'. no-pathing paint (ice walls, mesas): full-size CellAttribute_Pnp, read back as walls by the checks
        import numpy as _np
        from sc2forge import terrain as _T
        tt = _T.Terrain(64, 48, 'MarSaraEx2'); mk = _np.zeros((48, 64), bool); mk[10:20, 30:40] = True; tt.paint_no_pathing(mk)
        pb = tt.files().get('CellAttribute_Pnp', b'')
        ok(len(pb) == 64 * 48 + 4 and int.from_bytes(pb[:4], 'little') == 64 * 48 * 8 and pb[4 + 15 * 64 + 35] == 255 and pb[4 + 5 * 64 + 5] == 0,
           'Terrain.paint_no_pathing writes a full-size CellAttribute_Pnp (header w*h*8, 255 on painted cells, row 0 = y 0)')
        # 2a''. a real shallow pool (0.2 deep over walkable ground) behind a self-closing CWater entry is valid, visible liquid
        sp = os.path.join(tmp, 'pool', 'comp'); shutil.copytree(comp, sp); _water(sp, 'Tarsonis', lambda lo, hi: lo + 0.2, self_closing=True)
        import measure_liquid as _ML
        wr = K.REGISTRY['water_layer']['fn'](K.Ctx(sp)); mr = _ML.measure(sp)
        ok(not any(st == 'FAIL' for st, _ in wr) and mr['shallow_liquid_share'] > 0 and abs(mr['surface']['Tarsonis'] - (mr['surface']['Tarsonis'])) < 1e-9,
           'water_layer and measure_liquid accept a real shallow pool behind a self-closing CWater (%s; shallow %.1f %%)' % ((wr or [('', '')])[0][1][:90], 100 * mr['shallow_liquid_share']))
        ok(_ML.parse_water('<Catalog><CWater id="HavenCreep"/><CWater id="Shakuras"><State index="0"><Height value="4"/></State></CWater></Catalog>')[0] == {'HavenCreep': {'parent': None, 'height': None}, 'Shakuras': {'parent': None, 'height': 4.0}},
           'measure_liquid.parse_water: a self-closing CWater carries no height and the next entry keeps its own (Ephemeron Shakuras 4.0)')
        # 2b. ladder mutations (on the ladder example)
        lad = os.path.join(tmp, 'lad', 'Example.SC2Map'); load(os.path.join(ROOT, 'examples', 'cinder_steps_ladder', 'build.py')).make().build(lad)
        lcomp = lad[:-len('.SC2Map')] + '_components'
        __import__('selftest_loading').run_tests(ok, comp, lcomp)
        for name, (chk, fn) in ladder_mutations(lcomp).items():
            d = os.path.join(tmp, 'lmut', re.sub(r'\W+', '_', name)); shutil.copytree(lcomp, d)
            ok(not fails(d, chk)[0], 'check %s passes on the unmutated ladder example' % chk)
            ladder_mutations(d)[name][1]()
            if name.startswith('WARN: '):
                res = K.REGISTRY[chk]['fn'](K.Ctx(d)); ok(any(st == 'WARN' for st, _ in res) and not any(st == 'FAIL' for st, _ in res), 'check %s warns on "%s"' % (chk, name))
            else:
                f, why = fails(d, chk); ok(f, 'check %s fails on "%s"' % (chk, name))
        covered = {v[0] for v in mutations(comp).values()} | {v[0] for v in ladder_mutations(lcomp).values()}
        for n, r in K.REGISTRY.items():
            if r['scope'] == 'map' and n not in covered and n != 'ladder_layout': ok(False, 'map check %s has no known-bad fixture' % n)
        # 3. delivery checks
        dd = os.path.join(tmp, 'deliv'); os.makedirs(dd); dm = os.path.join(dd, 'Fixture.SC2Map'); shutil.copy(good, dm)
        PV.add_prompt(dm, 'selftest prompt', 'selftest', '1', 'unknown'); PV.record_build(dm, 'selftest')
        for (b, r, expect) in (('brief_good.md', 'review_good.md', False), ('brief_bad.md', 'review_bad.md', True)):
            shutil.copy(os.path.join(FX, b), os.path.join(dd, 'Design_Brief.md')); shutil.copy(os.path.join(FX, r), os.path.join(dd, 'Self_Review.md'))
            for chk in ('design_brief', 'self_review', 'exceptions', 'provenance', 'mechanic_variety', 'ai_plan', 'loading_art_freshness', 'model_reuse'):
                if chk in ('exceptions', 'provenance') and expect: continue
                f, why = fails(dm, chk); ok(f == expect, 'check %s %s on %s/%s %s' % (chk, 'fails' if expect else 'passes', b, r, why))
        # 3b. mechanic variety and AI plan on the delivery brief (2026-12-09)
        good_txt = open(os.path.join(FX, 'brief_good.md'), encoding='utf-8').read()
        def brief_with(txt): open(os.path.join(dd, 'Design_Brief.md'), 'w', encoding='utf-8').write(txt)
        prev = os.path.join(dd, 'prev_brief.md'); open(prev, 'w', encoding='utf-8').write('SIGNATURE_MECHANICS: area field\n')
        brief_with(good_txt.replace('PREVIOUS_MISSION_BRIEF: none (first chapter)', 'PREVIOUS_MISSION_BRIEF: ' + prev))
        ok(fails(dm, 'mechanic_variety')[0], 'check mechanic_variety fails when the previous chapter had the same signature mechanic')
        brief_with(good_txt.replace('PREVIOUS_MISSION_BRIEF: none (first chapter)', 'PREVIOUS_MISSION_BRIEF: ' + prev) + 'MECHANIC_REPEAT: area field :: the second chapter returns to the same ward valley on purpose because the story revisits it\n')
        ok(not fails(dm, 'mechanic_variety')[0], 'check mechanic_variety accepts a repeat with a written story reason')
        open(prev, 'w', encoding='utf-8').write('SIGNATURE_MECHANICS: enemy drops (Hercules)\n')
        brief_with(good_txt.replace('area field, timed hold', 'area field, timed hold, medivac drops').replace('PREVIOUS_MISSION_BRIEF: none (first chapter)', 'PREVIOUS_MISSION_BRIEF: ' + prev))
        ok(fails(dm, 'mechanic_variety')[0], 'check mechanic_variety treats Hercules and Medivac drops as one family')
        brief_with(good_txt.replace('SIGNATURE_MECHANICS: area field, timed hold', 'SIGNATURE_MECHANICS: timed hold'))
        ok(fails(dm, 'mechanic_variety')[0], 'check mechanic_variety fails when the map uses a mechanic the brief does not declare')
        brief_with(good_txt.replace('AI_PLAN: P3', 'XX_PLAN: P3'))
        ok(fails(dm, 'ai_plan')[0], 'check ai_plan fails when a scripted player has no AI_PLAN line')
        brief_with(good_txt.replace('P2 :: expand', 'P2 :: static'))
        ok(fails(dm, 'ai_plan')[0], 'check ai_plan fails when a melee-AI player is declared static')
        brief_with(good_txt.replace('P3 :: static', 'P3 :: rebuild'))
        ok(fails(dm, 'ai_plan')[0], 'check ai_plan fails when a scripted player is declared rebuild')
        brief_with(good_txt.replace(' :: The raiders have a camp and want the free flank basins for their gas, so the AI settles them and the player must contest them', ' :: too short'))
        ok(fails(dm, 'ai_plan')[0], 'check ai_plan fails on an AI_PLAN without a real reason')
        __import__('selftest_tech').delivery_tests(ok, fails, dm, dd, good_txt, brief_with, tmp)   # tech_level, tech_chapter_fit, tech_progression (tools/selftest_tech.py)
        shutil.copy(os.path.join(FX, 'brief_good.md'), os.path.join(dd, 'Design_Brief.md'))
        with open(os.path.join(dd, 'Design_Brief.md'), 'a') as fh: fh.write('\nGEN-RES-02_OK: intended\n')
        ok(fails(dm, 'exceptions')[0], 'check exceptions fails on a generic exception reason')
        shutil.copy(os.path.join(FX, 'brief_good.md'), os.path.join(dd, 'Design_Brief.md'))
        try: PV.add_prompt(dm, 'x', 'selftest', '1', 'gpt-x'); ok(False, 'provenance rejects placeholder model names')
        except ValueError: ok(True, 'provenance rejects placeholder model names')
        open(dm, 'ab').write(b'edited'); ok(fails(dm, 'provenance')[0], 'check provenance fails on an unrecorded human edit')
        # 4. runner exit codes
        badmap = os.path.join(tmp, 'mut', 'no_doodads')
        r1 = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'checks', 'run_all.py'), badmap, '--map-only'], capture_output=True)
        r0 = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'checks', 'run_all.py'), good, '--map-only'], capture_output=True)
        ok(r1.returncode == 1, 'run_all.py exits 1 on a bad map'); ok(r0.returncode == 0, 'run_all.py exits 0 on the good map')
        zp = os.path.join(ROOT, 'output', 'delivery', 'no_doodads_delivery.zip')
        rd = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'deliver.py'), badmap], capture_output=True)
        ok(rd.returncode == 1 and not os.path.exists(zp), 'deliver.py refuses a bad map and writes no ZIP')
        # 5. examples
        exs = sorted(glob.glob(os.path.join(ROOT, 'examples', '*', 'build.py')))
        ok(len(exs) >= 3, '%d examples (need >= 3 that differ)' % len(exs))
        for ex in exs:
            src = open(ex).read(); ok('STRUCTURE-ONLY' in src, '%s is marked structure-only' % os.path.relpath(ex, ROOT))
            out = os.path.join(tmp, 'ex', os.path.basename(os.path.dirname(ex)), 'Example.SC2Map')
            load(ex).make().build(out)
            ex_brief = os.path.join(os.path.dirname(ex), 'Design_Brief.md')
            if os.path.isfile(ex_brief):
                shutil.copy(ex_brief, os.path.join(os.path.dirname(out), 'Design_Brief.md'))
            bad = [r for r in __import__('run_all').run(out, ('map',)) if r['status'] == 'FAIL']
            ok(not bad, 'example %s passes all map checks %s' % (os.path.basename(os.path.dirname(ex)), [r['check'] + ': ' + r['msg'] for r in bad][:3]))
            ok(fails(out, 'not_example')[0], 'not_example rejects example %s' % os.path.basename(os.path.dirname(ex)))
        # 5b. ten-part setup: skills, decision logic, workflows, good/bad examples
        rs = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'selftest_examples.py')], capture_output=True, text=True)
        bad = [l.strip() for l in rs.stdout.splitlines() if l.strip().startswith('FAIL')]
        ok(rs.returncode == 0, 'setup and examples selftest (tools/selftest_examples.py): %s' % ('; '.join(bad)[:300]))
        # 5c. tech-tree data consistency: known-bad mutations of data/techtrees.json (tools/checks/checks_tech.py)
        import copy
        _td = json.load(open(os.path.join(ROOT, 'data', 'techtrees.json'))); _tf = K.REGISTRY['techtree_data']['fn']
        ok(all(s != 'FAIL' for s, _ in _tf(None, _td)), 'check techtree_data passes on data/techtrees.json')
        def _tm(fn):
            d = copy.deepcopy(_td); fn(d); return any(s == 'FAIL' for s, _ in _tf(None, d))
        _E = lambda d: d['versions']['lotv']['races']['Terran']['entries']
        ok(_tm(lambda d: _E(d)['Marauder']['produced_by'][0].update(producer='Nowhere')), 'check techtree_data fails on an unknown producer')
        ok(_tm(lambda d: _E(d).pop('Cyclone')), 'check techtree_data fails when a LotV unit is missing from the roster')
        ok(_tm(lambda d: _E(d).update(Bogus=dict(_E(d)['Marauder'], kind='unit'))), 'check techtree_data fails on an unknown catalog id / extra unit')
        ok(_tm(lambda d: _E(d)['Thor']['produced_by'][0].update(requires={'id': 'x', 'expr': '', 'tree': {'unit': 'Thor'}, 'units': ['Thor'], 'upgrades': []})), 'check techtree_data fails on a requirement cycle (unit not reachable)')
        # 5d. mods: check_mod.py mutations (GEN-MOD-01..12, tools/selftest_mod.py)
        rm = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'selftest_mod.py')], capture_output=True, text=True)
        bad = [l.strip() for l in rm.stdout.splitlines() if l.strip().startswith('FAIL')]
        ok(rm.returncode == 0, 'mod checks selftest (tools/selftest_mod.py): %s' % ('; '.join(bad)[:300] or rm.stderr[-300:]))
        # 5e. M3 structural check: synthetic fixtures (tools/selftest_m3_struct.py); needs m3studio io_m3 to write them
        sys.path.insert(0, os.path.join(ROOT, 'tools', 'sc2model'))
        if __import__('m3common').find_m3studio():
            rs3 = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'selftest_m3_struct.py')], capture_output=True, text=True)
            bad = [l.strip() for l in rs3.stdout.splitlines() if l.strip().startswith('FAIL')]
            ok(rs3.returncode == 0, 'M3 structural check selftest (tools/selftest_m3_struct.py): %s' % ('; '.join(bad)[:300] or rs3.stderr[-300:]))
        else:
            print('SKIP M3 structural check selftest (tools/selftest_m3_struct.py): m3studio io_m3.py not found')
        rm = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'selftest_morph_attachments.py')], capture_output=True, text=True)
        bad = [l.strip() for l in rm.stdout.splitlines() if l.strip().startswith('FAIL')]
        ok(rm.returncode == 0, 'morph attachment selftest (tools/selftest_morph_attachments.py): %s' % ('; '.join(bad)[:300] or rm.stderr[-500:]))
        rv = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'selftest_visual_preservation.py')], capture_output=True, text=True)
        bad = [l.strip() for l in rv.stdout.splitlines() if l.strip().startswith('FAIL')]
        ok(rv.returncode == 0, 'visual preservation selftest (tools/selftest_visual_preservation.py): %s' % ('; '.join(bad)[:300] or rv.stderr[-500:]))
        if __import__('m3common').find_m3studio():
            rp = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'selftest_unit_poses.py')], capture_output=True, text=True)
            bad = [l.strip() for l in rp.stdout.splitlines() if l.strip().startswith('FAIL')]
            ok(rp.returncode == 0, 'unit pose selftest (tools/selftest_unit_poses.py): %s' % ('; '.join(bad)[:300] or rp.stderr[-300:]))
        else:
            print('SKIP unit pose selftest (tools/selftest_unit_poses.py): m3studio io_m3.py not found')
        if __import__('m3common').find_m3studio():
            ru = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'selftest_unit_models_main.py')], capture_output=True, text=True)
            bad = [l.strip() for l in ru.stdout.splitlines() if l.strip().startswith('FAIL')]
            ok(ru.returncode == 0, 'main unit-model check selftest (tools/selftest_unit_models_main.py): %s' % ('; '.join(bad)[:300] or ru.stderr[-300:]))
        else:
            print('SKIP main unit-model check selftest (tools/selftest_unit_models_main.py): m3studio io_m3.py not found')
        rri = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'selftest_range_indicators.py')], capture_output=True, text=True)
        rmo = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'selftest_mission_opening.py')], capture_output=True, text=True)
        ok(rmo.returncode == 0, 'mission opening selftest (tools/selftest_mission_opening.py): %s' % (rmo.stdout[-300:] or rmo.stderr[-300:]))
        bad = [l.strip() for l in rri.stdout.splitlines() if l.strip().startswith('FAIL')]
        ok(rri.returncode == 0, 'range indicator selftest (tools/selftest_range_indicators.py): %s' % ('; '.join(bad)[:300] or rri.stderr[-300:]))
        # 5f. sc2forge catalog output: no entry class may be dropped silently (CTurret was lost before)
        sys.path.insert(0, os.path.join(ROOT, 'tools', 'lib'))
        from sc2forge.custom import Catalog as _Cat
        _c = _Cat(); _c._add('CTurret', 'VSF_SelftestTurret', None, ['<YawArc value="120"/>'])
        ok('Base.SC2Data\\GameData\\TurretData.xml' in _c.files(), 'sc2forge writes CTurret entries to TurretData.xml')
        _c = _Cat(); _c._add('CUnknownThing', 'VSF_SelftestUnknown', None, [])
        try: _c.files(); _raised = False
        except ValueError: _raised = True
        ok(_raised, 'sc2forge raises on a catalog class without a file mapping instead of dropping it')
        # 6. repository
        for n in ('repo_clean', 'rules_traceability'):
            res = K.REGISTRY[n]['fn'](None); ok(all(s != 'FAIL' for s, _ in res), 'repository check %s: %s' % (n, '; '.join(m for s, m in res if s == 'FAIL')[:300]))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    nf = sum(1 for c, _ in results if not c)
    print('\nselftest: %d FAIL of %d' % (nf, len(results))); sys.exit(1 if nf else 0)

if __name__ == '__main__': main()
