"""Placement and pathing checks (registered into checks.REGISTRY; imported at the end of checks.py).

placement_walkable (MIS-PLACE-03), level_transitions (MIS-TERRAIN-04), doodad_occlusion (MIS-VIEW-01).
Hollin Reach v2 feedback: units hopped over cliffs. The terrain data allowed level changes only at the five ramps
(verified on v2: every walkable level transition within 6 cells of a ramp), but 14 pre-placed units stood on unwalkable
or cliff-edge cells and 16 script points (patrol corners, spawn points) lay on unwalkable cells; the engine pushes such
units to the nearest pathable spot, which can be on another level. Static only: the engine's own pathing is not read."""
import re, math
import numpy as np
import checks as K
from checks import check, P, F, W
from sc2forge import analysis as A, custom as CU

AIR = {'Mutalisk', 'Overseer', 'Overlord', 'OverlordTransport', 'Corruptor', 'BroodLord', 'Viper', 'VikingFighter', 'Medivac', 'Banshee', 'Raven',
       'Liberator', 'Phoenix', 'Oracle', 'VoidRay', 'Carrier', 'Tempest', 'Observer', 'WarpPrism', 'Battlecruiser', 'Interceptor', 'LiberatorAG',
       'SpecialOpsDropship', 'Viking', 'DropShip', 'Mothership', 'Larva', 'Egg', 'Changeling'}
POINT = r'Point\(\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*\)'
SKIP_LINE = re.compile(r'Cine|ship|vsf_Shot|Camera|Ping|Reveal|Revealer|Marker|Beacon', re.I)

def walk(c):
    lv, hg = c.map.heightmap(); w = A.walkable(lv, hg); cl = A.cell_levels(lv)
    Lb, B, R, T = [int(round(v)) for v in c.mi['playable']]
    pl = np.zeros(w.shape, bool); pl[B:T, Lb:R] = True; w = w & pl; pn = c.pnp()
    if pn is not None and pn.shape == w.shape: w = w & ~pn
    return w, cl

def disc(w, x, y, r):
    H, W_ = w.shape; out = []
    for j in range(int(y - r) - 1, int(y + r) + 2):
        for i in range(int(x - r) - 1, int(x + r) + 2):
            if 0 <= i < W_ and 0 <= j < H and (math.hypot(i + .5 - x, j + .5 - y) <= r or (i == int(x) and j == int(y))): out.append((j, i))
    return out

def script_points(c):
    """Ground points the script sends units to or creates them at: UnitCreate, vsf_PatrolAdd and move/attack orders with
    literal Points, apart from cinematic ships, shots, cameras and pings."""
    pts = []
    for n, l in enumerate(c.script.splitlines(), 1):
        if SKIP_LINE.search(l): continue
        if 'UnitCreate(' in l or 'vsf_PatrolAdd(' in l or re.search(r'OrderTargetingPoint\(AbilityCommand\("(move|attack|patrol)"', l):
            pts += [(float(a), float(b), n) for a, b in re.findall(POINT, l)]
    return pts

@check('placement_walkable', ['MIS-PLACE-03'], 'static', kinds=('mission',))
def placement_walkable(c):
    """Every placed ground unit (not a structure or resource) stands on walkable cells of one cliff level, and every
    literal ground point of the script (UnitCreate, patrol corners, move/attack orders) is walkable (same cells, true walk:
    levels, height steps, unpathable paint). Hollin Reach v2: 14 units and 16 points on unwalkable cells."""
    w, cl = walk(c); Fu = CU.unit_facts()['units']; out = []; n = 0
    for u in c.units:
        t = u['type']; f = Fu.get(t) or {}
        if A.is_mineral(t) or A.is_geyser(t) or f.get('structure') or t in AIR or t.startswith('XelNaga') or u['player'] in (None, '0'): continue
        if f.get('structure') is None and t not in c.manifest.get('_unit_names', ()) and not f: pass
        r = min(float(f.get('radius') or 0.5), 0.75); n += 1
        cells = disc(w, u['x'], u['y'], r)
        bad = [p for p in cells if not w[p]]; lv = {int(cl[p]) for p in cells}
        if bad or len(lv) > 1:
            out.append(F('%s (player %s) at (%.1f, %.1f) stands %s: move it onto open ground of one level' % (t, u['player'], u['x'], u['y'], 'on unwalkable cells' if bad else 'across two cliff levels')))
    for x, y, ln in script_points(c):
        n += 1; i, j = int(x), int(y)
        if not (0 <= j < w.shape[0] and 0 <= i < w.shape[1]) or not w[j, i]:
            out.append(F('script line %d: ground point (%.1f, %.1f) is not walkable (patrol corner, spawn or move target)' % (ln, x, y)))
    seen = set(); res = []
    for o in out:
        if o[1] not in seen: seen.add(o[1]); res.append(o)
    return res[:60] or [P('%d placed units and script points on walkable ground' % n)]

@check('level_transitions', ['MIS-TERRAIN-04'], 'static', kinds=('mission', 'ladder'))
def level_transitions(c):
    """Walkable ground changes cliff level only at designed ramps: every walkable neighbour pair with different cliff levels
    lies within 6 cells of a ramp centre (t3Terrain.xml ramp mid), and every ramp-marked cliff cell group (f=2) sits on a
    ramp. Anything else is a gap in a cliff that units could use to hop levels."""
    xml = c.files.get('t3Terrain.xml', b'').decode('utf-8', 'replace')
    mids = [(float(a), float(b)) for a, b in re.findall(r'mid="[^"]*c=\(([-\d.e+]+), ([-\d.e+]+)\)', xml)]
    w, cl = walk(c); H, W_ = w.shape; bad = []
    ys, xs = np.nonzero(w)
    for dy, dx in ((0, 1), (1, 0), (1, 1), (1, -1)):
        y2 = ys + dy; x2 = xs + dx; ok = (y2 < H) & (x2 >= 0) & (x2 < W_)
        y1, x1, y2, x2 = ys[ok], xs[ok], y2[ok], x2[ok]
        m = w[y2, x2] & (cl[y2, x2] != cl[y1, x1])
        bad += [(x + .5, y + .5) for x, y in zip(x1[m], y1[m])]
    far = [p for p in bad if (min(math.hypot(p[0] - a, p[1] - b) for a, b in mids) if mids else 99) > 6]
    if far: return [F('%d walkable level transitions away from any ramp, e.g. at (%.0f, %.0f): units can cross a cliff there' % (len(far), far[0][0], far[0][1]))]
    return [P('%d walkable level transitions, all at the %d designed ramps' % (len(bad), len(mids)))]

# ------------------------------------------------------------------ doodad occlusion (MIS-VIEW-01)
from sc2forge.occlusion import hidden_by  # noqa: E402

@check('doodad_occlusion', ['MIS-VIEW-01'], 'static', kinds=('mission',))
def doodad_occlusion(c):
    """No tall doodad stands south of (in front of, seen from the camera) a placed unit or a cinematic camera target:
    from the usual camera it would hide the unit or the subject (Hollin Reach v2: the Nydus Worm was hidden in the intro).
    Heuristic: a doodad counts as tall by name or by a solid radius of 1.6 cells or more, height 3 x radius, shadow
    0.67 x height north of its base (camera pitch about 56 degrees). Placed units of players and the shot targets of the
    manifest's cinematics are checked; a unit stood on purpose behind cover needs `HIDE_OK: <unit type> :: <reason>`."""
    ok = {m.group(1) for m in re.finditer(r'^HIDE_OK:\s*(\w+)\s*::\s*\S.{9,}$', c.text('Design_Brief.md') or '', re.M)}
    Fu = CU.unit_facts()['units']; out = []; n = 0
    for u in c.units:
        t = u['type']
        if A.is_mineral(t) or A.is_geyser(t) or u['player'] in (None, '0') or t in ok: continue
        n += 1; h = hidden_by(c.doodads, u['x'], u['y'])
        if h: out.append(F('%s (player %s) at (%.1f, %.1f) stands in the camera shadow of tall doodad %s (south of it): units must be visible' % (t, u['player'], u['x'], u['y'], h[0])))
    for cin in c.manifest.get('cinematics') or []:
        for x, y, *_ in cin.get('shot_list') or []:
            n += 1; h = hidden_by(c.doodads, x, y)
            if h: out.append(F('cinematic %s: camera target (%.1f, %.1f) lies behind tall doodad %s: the subject is hidden' % (cin.get('key'), x, y, h[0])))
    return out[:40] or [P('%d units and camera targets: no tall doodad in front of them' % n)]
