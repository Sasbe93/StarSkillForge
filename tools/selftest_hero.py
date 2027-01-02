"""Known-bad mutations for the hero-mission checks in tools/checks/checks_hero.py (merged into selftest.mutations).
A name starting with 'WARN: ' expects the check to WARN (not FAIL); the other mutations expect FAIL. The fixture is a base
mission, so each mutation declares a MISSION_TYPE in a brief beside the map and the fixture's open, well-supplied layout
breaks the hero rules (corridors, supply ratio, doodad types), as designed."""
import os, re, json

NB = 'the squad has no base and nothing to build because the whole mission is a raid through the enemy research site'

def _start_at(c, x, y):
    p = os.path.join(c, 'StarSkillForge', 'manifest.json'); d = json.load(open(p))
    d['players'][0]['start'] = [x, y]; json.dump(d, open(p, 'w'))

def _tunnels(c, width=4):
    """Paint everything unpathable except a serpentine of `width`-cell tunnels (Hollin Reach v2: 4-6 wide for 42 cells)."""
    import numpy as np
    from sc2forge import reader
    mi = reader.read_map(c).mapinfo(); W, H = mi['width'], mi['height']; L, B, R, T = [int(round(v)) for v in mi['playable']]
    g = np.ones((H, W), np.uint8); y = B + 8; left = True
    while y + width < T - 8:
        g[y:y + width, L + 8:R - 8] = 0
        x = (R - 8 - width) if left else (L + 8)
        g[y:min(y + 20, T - 8), x:x + width] = 0; y += 20; left = not left
    open(os.path.join(c, 'CellAttribute_Pnp'), 'wb').write(b'\x00\x00\x00\x00' + g.tobytes())

def _open_plateau(c, k=21):
    """Paint unpathable everything except the ground where a k x k square fits: one open plateau, no corridors."""
    import numpy as np
    from scipy import ndimage as ndi
    import checks as K, checks_hero as CH
    w = CH._walk(K.Ctx(c)); g = (~ndi.binary_opening(w, np.ones((k, k)))).astype(np.uint8)
    open(os.path.join(c, 'CellAttribute_Pnp'), 'wb').write(b'\x00\x00\x00\x00' + g.tobytes())

def _few_doodads(c):
    p = os.path.join(c, 'Objects')
    s = open(p, encoding='utf-8').read()
    pat = r'(<ObjectDoodad\b[^>]*\bType=")([^"]+)'
    types = list(dict.fromkeys(m.group(2) for m in re.finditer(pat, s)))[:10]
    if not types:
        return
    keep = set(types)
    n = [0]
    def change(m):
        if m.group(2) in keep:
            return m.group(0)
        t = types[n[0] % len(types)]
        n[0] += 1
        return m.group(1) + t
    open(p, 'w', encoding='utf-8').write(re.sub(pat, change, s))

def mutations(c, sub, rewrite):
    brief = lambda txt: open(os.path.join(os.path.dirname(os.path.abspath(c)), 'Design_Brief.md'), 'w', encoding='utf-8').write(txt)
    S = os.path.join(c, 'MapScript.galaxy')
    typ = lambda t, extra='': brief('NO_BASE: %s\nMISSION_TYPE: %s\n%s' % (NB, t, extra))
    def alarm():
        p = os.path.join(c, 'StarSkillForge', 'manifest.json'); d = json.load(open(p))
        d['alarm'] = dict(target=1, sensors=1, watchers=0, detectors=0, on_alarm='', on_call='', cap='3', consequence='x', radii=[8.0])
        json.dump(d, open(p, 'w'))
    def marines(n):
        rows = ''.join('    <ObjectUnit Id="%d" Position="%.1f,%.1f,0" Rotation="1.0" UnitType="Marine" Player="2"/>\n' % (931000 + i, 60.0 + (i % 6), 56.0 + i // 6) for i in range(n))
        sub(os.path.join(c, 'Objects'), '</PlacedObjects>', rows + '</PlacedObjects>')
    def no_reveals():
        rewrite(S, lambda t: re.sub(r'\b(VisRevealerCreate|VisRevealArea|PingCreate|vsf_Ping)\s*\(', r'x_\1(', t))
    return {
        'NO_BASE mission that declares no MISSION_TYPE': ('hero_mission_type', lambda: brief('NO_BASE: %s\n' % NB)),
        'MISSION_TYPE hero without the NO_BASE line': ('hero_mission_type', lambda: brief('MISSION_TYPE: hero\n')),
        'WARN: hero mission outline above the Blizzard quartile (50 % straight runs)': ('hero_outline', lambda: typ('hero')),
        'hero mission on one open plateau (corridor share 0)': ('hero_corridors', lambda: (typ('infiltration'), _open_plateau(c))),
        'hero mission on one open plateau (ridge 16+ wide above the Blizzard max)': ('hero_corridor_widths', lambda: (typ('infiltration'), _open_plateau(c))),
        'cave of constant 4-wide tunnels (Hollin Reach v2)': ('hero_corridor_widths', lambda: (typ('cave'), _tunnels(c))),
        'WARN: hero mission with 4-9 cell wide ramps': ('hero_ramps', lambda: typ('hero')),
        'cave mission without cave feel': ('hero_cave_share', lambda: typ('cave')),
        'WARN: hero mission with an enemy-to-start supply ratio under 1': ('hero_forces', lambda: typ('hero')),
        'pre-placed enemy group not thinned on Easy (Hollin Reach v2)': ('difficulty_easy', lambda: marines(6)),
        'hero mission encounter far above the hero-weighted start force (Hollin Reach v2)': ('hero_encounters', lambda: (typ('hero'), marines(40))),
        'WARN: hero mission with 1 vision reveal': ('hero_reveals', lambda: typ('hero')),
        'hero mission whose objectives are neither revealed nor pinged': ('hero_reveals', lambda: (typ('hero'), no_reveals())),
        'infiltration alarm network shown only by rings (no light or camera props)': ('hero_stealth_cues', lambda: (typ('infiltration'), alarm())),
        'hero mission with 10 doodad types': ('hero_doodads', lambda: (typ('hero'), _few_doodads(c))),
        'cave mission with a player Overseer (Hollin Reach v1)': ('hero_cave_air', lambda: (typ('cave'), sub(os.path.join(c, 'Objects'), '</PlacedObjects>', '    <ObjectUnit Id="930001" Position="30.0,66.0,0" Rotation="1.0" UnitType="Overseer" Player="1"/>\n</PlacedObjects>'))),
        'hero mission with two routes right at the start (Hollin Reach v1)': ('hero_start_routes', lambda: (typ('hero'), _start_at(c, 40, 56))),
    }
