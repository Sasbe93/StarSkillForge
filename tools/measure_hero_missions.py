#!/usr/bin/env python3
"""Measure Blizzard's no-base hero missions (squad or hero, no economy) and our own the same way; see docs/knowledge/sc2-hero-missions.md.

Covers infiltration, cave and escape missions: terrain shape, forces, script and doodad numbers.

  python3 tools/measure_hero_missions.py [--ref DIR] [--ours DIR ...] [--json OUT] [--all]

--ref   folder with the local Blizzard campaign extracts (default /workspace/starcraft2/ref/gd/campaigns); every
        `*.sc2map` folder with `MapScript.galaxy`, `Objects` and `t3Terrain.xml` is read.
--ours  folders of our own built maps (e.g. output/hollin_reach/HollinReach_components), measured with the same code.
--json  write the derived numbers (names and numbers only, no coordinates, no text) to this file.
--all   print every mission, not only the classified no-base ones.

Only derived numbers leave this tool. Nothing from the Blizzard files is copied or stored; the unit supply table is read
from the local game-data copy at run time. The Blizzard extracts have no MapInfo, height map or pathing layer, so
everything about the terrain comes from the cliff-cell grid (edges.cliff_grid: 2x2-cell blocks that carry cliff
geometry) and the ramp list; playable bounds, cliff levels and true pathing are NOT available for them.
"""
import os, sys, re, glob, json, math, argparse, statistics
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, 'lib'))
import numpy as np
from scipy import ndimage as ndi
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from xml.etree import ElementTree as ET
from sc2forge import edges as E

REF_DEFAULT = '/workspace/starcraft2/ref/gd/campaigns'
DATA_ROOT = '/workspace/starcraft2/ref'
SPEED = 3.15            # cells per second at Faster for a Marine-speed unit (2.25 x 1.4)
HALLS = re.compile(r'^(CommandCenter|Nexus|Hatchery|Lair|Hive|OrbitalCommand|PlanetaryFortress|Warp?Gate)', re.I)
HALL_STRICT = re.compile(r'^(CommandCenter|Nexus|Hatchery|Lair|Hive|OrbitalCommand|PlanetaryFortress)(Flying)?$')
WORKERS = {'SCV', 'Drone', 'Probe', 'MULE'}
NEUTRALISH = re.compile(r'Scrap|Salvage|\bDog\b|Civilian|Colonist|Scientist|Prisoner|Hut\b|Critter|Cow|Yeti|Lyote|Anteplott|Crate|Food1000|Pallet|Beacon|Destructible|Rock|Debris|Mineral|Gas|Geyser|Relic|Shrine|Pylon$|InvisiblePylon|Egg$|CreepTumor|Overlord$|Cocoon', re.I)
DEFENSE = re.compile(r'Turret|Bunker|Cannon|Spine|Spore|SentryGun|PlanetaryFortress|Artillery|Tower|AutoTurret|Gun\b', re.I)
STRUCT = re.compile(r'Depot|Barracks|Factory|Starport|Compound|Academy|Bay$|Armory|Hatchery|Lair|Hive|Extractor|Pool|Warren|Den$|Nest|Spire|Cavern|Nexus|Gateway|Forge|Core$|Stargate|Beacon|Archive|Council|Fleetbeacon|Refinery|Assimilator|Silo|Hut|Command', re.I)
STOCK_ABILS = {'move', 'stop', 'attack', 'HoldFire', 'Rally', 'BuildInProgress', 'attackProtossBuilding', 'Cheer', 'Dance', 'BuildNydusCanal', 'que1', 'que5', 'que5Addon', 'RallyEgg', 'BurrowDown', 'BurrowUp'}

# ---------------------------------------------------------------- unit data (names -> supply, abilities), read at run time
_U = None
def unit_table():
    global _U
    if _U is not None: return _U
    files = sorted(glob.glob(DATA_ROOT + '/gd_extra/*/base.sc2data/GameData/UnitData.xml') + glob.glob(DATA_ROOT + '/sdt/*/*/base.sc2data/GameData/UnitData.xml'))
    U = {}
    for f in files:
        try: root = ET.parse(f).getroot()
        except Exception: continue
        for e in root:
            i = e.get('id')
            if not i: continue
            u = U.setdefault(i, {'abils': []})
            if e.get('parent'): u['parent'] = e.get('parent')
            for c in e:
                if c.tag == 'Food' and c.get('value') is not None: u['food'] = float(c.get('value'))
                if c.tag == 'AbilArray' and c.get('Link'): u['abils'].append(c.get('Link'))
                if c.tag == 'Flags' and c.get('index') == 'Structure': u['struct'] = c.get('value') == '1'
    _U = U; return U

def _chain(t):
    U = unit_table(); n = 0
    while t and n < 25:
        yield U.get(t, {}); t = (U.get(t) or {}).get('parent'); n += 1

OURS_SUPPLY = {'VSF_Venn': 2.0, 'VSF_Watchman': 1.0, 'VSF_SableWatchman': 1.0, 'VSF_FreedInfestor': 2.0, 'VSF_Watchlight': 0.0, 'VSF_Tracer': 0.0,
               'VSF_SpecimenTank': 0.0, 'VSF_Marrec': 0.0, 'VSF_EchoLured': 0.0}   # our own custom units (design note section 9)

def supply_of(t):
    """Supply cost (positive) of a unit type, 0 for heroes/structures/unknown; second value: known?"""
    if t in OURS_SUPPLY: return OURS_SUPPLY[t], True
    for base in (t, re.sub(r'(Burrowed|Sieged|Lowered|Flying|Uprooted|Assault|Fighter)$', '', t)):
        for u in _chain(base):
            if 'food' in u: return max(-u['food'], 0.0), True
    return 0.0, t in unit_table()

def abilities_of(t):
    seen = []
    for u in _chain(t):
        for a in u.get('abils', []):
            if a not in seen: seen.append(a)
    return seen

# ---------------------------------------------------------------- Objects (placed units and doodads)
def read_objects(path):
    txt = open(path, encoding='utf8', errors='replace').read()
    units, doods, points, cams = [], [], [], 0
    for m in re.finditer(r'<ObjectUnit\b([^>]*)>', txt):
        a = dict(re.findall(r'(\w+)="([^"]*)"', m.group(1)))
        x, y = [float(v) for v in a.get('Position', '0,0,0').split(',')[:2]]
        units.append({'type': a.get('UnitType', ''), 'x': x, 'y': y, 'player': int(a.get('Player', 0)), 'scale': float(a.get('Scale', '1,1,1').split(',')[0])})
    for m in re.finditer(r'<ObjectDoodad\b([^>]*)>', txt):
        a = dict(re.findall(r'(\w+)="([^"]*)"', m.group(1))); x, y = [float(v) for v in a.get('Position', '0,0,0').split(',')[:2]]
        doods.append({'type': a.get('Type', ''), 'x': x, 'y': y})
    for m in re.finditer(r'<ObjectPoint\b([^>]*)>', txt):
        a = dict(re.findall(r'(\w+)="([^"]*)"', m.group(1))); x, y = [float(v) for v in a.get('Position', '0,0,0').split(',')[:2]]
        points.append({'name': a.get('Name', ''), 'type': a.get('Type', ''), 'x': x, 'y': y})
    cams = len(re.findall(r'<ObjectCamera\b', txt))
    return units, doods, points, cams

# ---------------------------------------------------------------- script helpers
def split_args(s):
    out, d, cur, q = [], 0, '', False
    for ch in s:
        if ch == '"': q = not q
        if not q:
            if ch in '([': d += 1
            elif ch in ')]': d -= 1
            elif ch == ',' and d == 0: out.append(cur.strip()); cur = ''; continue
        cur += ch
    out.append(cur.strip()); return out

def calls(src, name):
    """Yield the argument lists of every call `name(...)` in the script."""
    for m in re.finditer(r'\b' + re.escape(name) + r'\s*\(', src):
        i = m.end(); d = 1; q = False
        j = i
        while j < len(src) and d > 0:
            ch = src[j]
            if ch == '"': q = not q
            elif not q:
                if ch == '(': d += 1
                elif ch == ')': d -= 1
            j += 1
        yield split_args(src[i:j - 1]), m.start()

def functions(src):
    """name -> body of every top-level function (Galaxy: `type name (args) {` ... column-0 `}`)."""
    out = {}
    for m in re.finditer(r'^(?:static\s+)?(?:bool|void|int|fixed|string|text|point|unit|unitgroup|trigger)\s+(\w+)\s*\([^)]*\)\s*\{(.*?)^\}', src, re.S | re.M):
        out[m.group(1)] = m.group(2)
    return out

def fn_spans(src):
    """[(start, end, name)] of every top-level function definition with a body."""
    out = []
    for m in re.finditer(r'^(?:static\s+)?(?:bool|void|int|fixed|string|text|point|unit|unitgroup|trigger)\s+(\w+)\s*\([^)]*\)\s*\{', src, re.M):
        e = src.find('\n}', m.end()); out.append((m.start(), e if e > 0 else len(src), m.group(1)))
    return out

def fn_at(spans, pos):
    for a, b, n in spans:
        if a <= pos <= b: return n
    return ''

def pnum(x, pid=None):
    """Player number of an argument: a literal, a known constant, or the number inside a gv_pNN_NAME / gv_pLAYER_NN_NAME variable."""
    x = x.strip()
    if x.isdigit(): return int(x)
    if pid and x in pid: return pid[x]
    m = re.match(r'gv_[pP](?:LAYER)?_?0*(\d+)_', x)
    return int(m.group(1)) if m else None

def player_names(src):
    """Player constants of the script (`const int gv_p3_NAME = 3;`, also `gv_pLAYER_01_USER`)."""
    ms = re.findall(r'const int (gv_[pP](?:LAYER_)?_?\d+_?\w*|gv_\w*USER\w*) = (\d+);', src)
    return {int(n): nm for nm, n in ms}, {nm: int(n) for nm, n in ms}

# ---------------------------------------------------------------- terrain from the cliff grid
def block_grid(xml):
    g = E.cliff_grid(xml)
    m = re.search(r'<heightMap[^>]*dim="(\d+) (\d+)', xml); dx, dy = int(m.group(1)), int(m.group(2))
    cwb = (dx - 1) // 2; gc = np.zeros_like(g)          # f=1 cells only: real cliff walls (f=2 is a ramp or transition, f=0 painted but flat)
    for i, f in re.findall(r'<cc i="(\d+)" f="(\d+)"', xml):
        i = int(i)
        if f == '1' and i < g.size: gc[i // cwb, i % cwb] = True
    ramps = []
    for r in re.findall(r'<ramp [^>]*>', xml):
        lo = int(re.search(r'lo="(\d+)"', r).group(1)); hi = int(re.search(r'hi="(\d+)"', r).group(1))
        w = re.search(r'base="[^"]*w=([0-9.e+-]+)', r); ramps.append((lo, hi, float(w.group(1)) if w else 0.0))
    ts = re.search(r'tileSet="([^"]+)"', xml)
    return (g, gc), dx - 1, dy - 1, ramps, (ts.group(1) if ts else '')

def width_stats(free):
    """Ridge widths (in cells) of a free-block region: twice the distance to the nearest blocked block, at local maxima."""
    dt = ndi.distance_transform_edt(free)
    ridge = free & (dt >= ndi.maximum_filter(dt, size=3) - 1e-9) & (dt > 0)
    w = 2.0 * 2 * dt[ridge]          # blocks of 2 cells; width = 2 * dist
    return dt, w

def terrain_metrics(g, cw, ch, ramps, units, points, hostile_ids, p1_start, pnp=None, true_walk=None):
    """Shape metrics over all free ground of the map: blocks (2 x 2 cells) outside the outer ring that carry no cliff wall
    (f=1), regions of 40+ blocks only; for our maps with `true_walk`, walkable cells instead. `comp` = the part reachable from the
    player's start. NOTE: for Blizzard extracts this free ground includes sunken pits and other low ground that no unit walks
    on (no heights or levels are available), so areas are upper bounds."""
    M = {}
    g, gc = g
    om = E.outline_metrics(g); M['outline'] = om
    outer, inner = E.regions(g)
    if true_walk is None:
        free = ~outer & ~gc; scale = 2
    else:
        free = true_walk; scale = 1
    lab, n = ndi.label(free, np.ones((3, 3)))
    sizes = np.bincount(lab.ravel(), minlength=n + 1); keep = sizes >= (40 if scale == 2 else 160); keep[0] = False
    free = keep[lab]; lab, n = ndi.label(free, np.ones((3, 3))); sizes = np.bincount(lab.ravel(), minlength=n + 1)
    cell = scale * scale
    M['cells_free_all'] = int(free.sum()) * cell
    M['regions_ge_160_cells'] = int((sizes[1:] >= 40).sum()) if scale == 2 else int((sizes[1:] >= 160).sum())
    M['largest_region_share_of_free'] = round(float(sizes[1:].max() / max(free.sum(), 1)), 3) if n else 0
    M['cells_cliff_blocks'] = int(gc.sum()) * 4
    M['free_share_of_map'] = round(float(free.sum() * cell) / (cw * ch), 3)
    M['cells_inner'] = M['cells_free_all']
    dt = ndi.distance_transform_edt(free)
    ridge = free & (dt >= ndi.maximum_filter(dt, size=3) - 1e-9) & (dt > 0)
    w = 2.0 * scale * dt[ridge]
    M['ridge_width_p10_median_p90'] = [round(float(np.percentile(w, q)), 1) for q in (10, 50, 90)] if len(w) else None
    M['share_free_within_4_of_wall'] = round(float((dt[free] * scale <= 4.0).mean()), 3) if free.any() else None
    M['median_dist_to_wall_cells'] = round(float(np.median(dt[free]) * scale), 1) if free.any() else None
    k = max(1, int(round(12.0 / (2 * scale))))
    opened = ndi.binary_opening(free, structure=np.ones((2 * k + 1, 2 * k + 1)))
    M['share_in_corridors_lt12'] = round(1.0 - float(opened.sum()) / max(free.sum(), 1), 3)
    kc = max(1, int(round(24.0 / (2 * scale))))
    chamb = ndi.binary_opening(free, structure=np.ones((2 * kc + 1, 2 * kc + 1)))
    _, nch = ndi.label(chamb, np.ones((3, 3))); M['chambers_ge24_wide'] = int(nch)
    M['share_open_ge24_wide'] = round(float(chamb.sum()) / max(free.sum(), 1), 3)
    blocked = ~free
    lb, nb = ndi.label(blocked, np.ones((3, 3)))
    edge = set(np.unique(np.concatenate([lb[0], lb[-1], lb[:, 0], lb[:, -1]]))) - {0}
    islands = [i for i in range(1, nb + 1) if i not in edge and (lb == i).sum() * cell >= 16]
    M['loops_enclosed_islands'] = len(islands)
    M['ramps'] = len(ramps); M['ramp_width_median'] = round(float(np.median([r[2] for r in ramps])), 1) if ramps else None
    M['cliff_levels_from_ramps'] = max([r[1] for r in ramps], default=0)
    # the part reachable from the player's start
    sx, sy = int(p1_start[0] // scale), int(p1_start[1] // scale)
    sx = min(max(sx, 0), free.shape[1] - 1); sy = min(max(sy, 0), free.shape[0] - 1)
    if lab[sy, sx] == 0:
        d, idx = ndi.distance_transform_edt(lab == 0, return_indices=True); sy, sx = idx[0][sy, sx], idx[1][sy, sx]
    comp = lab == lab[sy, sx]
    M['cells_free_connected'] = int(comp.sum()) * cell
    M['start_region_share_of_free'] = round(float(comp.sum()) / max(free.sum(), 1), 3)
    return M, free, comp, scale

def geodesic(comp, scale, start, targets):
    """Shortest path length in cells over the free grid (8-connected) from start to each target (None if not reachable)."""
    H, W = comp.shape; idx = -np.ones(comp.shape, int); ys, xs = np.nonzero(comp); idx[ys, xs] = np.arange(len(ys))
    rows, cols, wts = [], [], []
    for dy, dx, wgt in ((0, 1, 1.0), (1, 0, 1.0), (1, 1, 1.4142), (1, -1, 1.4142)):
        y2, x2 = ys + dy, xs + dx; ok = (y2 >= 0) & (y2 < H) & (x2 >= 0) & (x2 < W)
        ok[ok] &= comp[y2[ok], x2[ok]]
        a = idx[ys[ok], xs[ok]]; b = idx[y2[ok], x2[ok]]
        rows += [a, b]; cols += [b, a]; wts += [np.full(len(a), wgt * scale)] * 2
    g = csr_matrix((np.concatenate(wts), (np.concatenate(rows), np.concatenate(cols))), shape=(len(ys), len(ys)))
    sx, sy = int(start[0] // scale), int(start[1] // scale); sx = min(max(sx, 0), W - 1); sy = min(max(sy, 0), H - 1)
    if idx[sy, sx] < 0:
        d, ii = ndi.distance_transform_edt(~comp, return_indices=True); sy, sx = ii[0][sy, sx], ii[1][sy, sx]
    dist = dijkstra(g, directed=False, indices=idx[sy, sx])
    out = []
    for x, y in targets:
        tx, ty = min(max(int(x // scale), 0), W - 1), min(max(int(y // scale), 0), H - 1)
        if idx[ty, tx] < 0:
            out.append(None); continue
        v = dist[idx[ty, tx]]; out.append(None if not np.isfinite(v) else float(v))
    return out

# ---------------------------------------------------------------- one mission
def analyse(d, ours=False, true_walk_fn=None):
    name = os.path.basename(d).replace('.sc2map', '')
    src = open(os.path.join(d, 'MapScript.galaxy'), encoding='utf8', errors='replace').read()
    units, doods, points, cams = read_objects(os.path.join(d, 'Objects'))
    xml = open(os.path.join(d, 't3Terrain.xml'), encoding='utf8', errors='replace').read() if os.path.exists(os.path.join(d, 't3Terrain.xml')) else None
    R = {'id': name}
    t = re.search(r'^// Name:\s*(.*)$', src, re.M); R['title'] = t.group(1).strip() if t else name
    pn, pid = player_names(src)
    for nm in set(re.findall(r'\bgv_[pP](?:LAYER)?_?\d+_\w+', src)):
        k = pnum(nm, None)
        if k is not None: pid.setdefault(nm, k); pn.setdefault(k, nm)
    # --- players
    ally = {1}
    for a in re.finditer(r'(?:SetAlliance|SetAllianceOneWay)\((\w+), (\w+), libNtve_ge_AllianceSetting_(\w+)\)', src):
        x, y, s = a.groups(); x = pnum(x, pid) or -1; y = pnum(y, pid) or -1
        if s.startswith('Ally') and (x == 1 or y == 1): ally |= {x, y}
    present = sorted({u['player'] for u in units})
    if ours:
        hostile = [p for p in present if p not in (0, 1)]
    else:
        hostile = [p for p in present if p not in ally and p > 1 and not re.search(r'ALLIED|NEUTRAL|CIVIL|PRISONER|COLON', pn.get(p, ''), re.I)]
    R['hostile_players'] = hostile; R['allied_players'] = sorted(p for p in ally if p != 1)
    # --- player 1: placed, script-created
    p1 = [u for u in units if u['player'] == 1]
    R['p1_placed'] = len(p1); R['p1_halls_placed'] = sum(1 for u in p1 if HALL_STRICT.match(u['type'])); R['p1_workers_placed'] = sum(1 for u in p1 if u['type'] in WORKERS)
    mil = [u for u in p1 if not HALLS.match(u['type']) and not STRUCT.search(u['type']) and u['type'] not in WORKERS and not NEUTRALISH.search(u['type'])]
    R['p1_placed_army_units'] = len(mil); R['p1_placed_army_supply'] = round(sum(supply_of(u['type'])[0] for u in mil), 1)
    R['p1_placed_types'] = sorted({u['type'] for u in mil})[:8]
    creates = []
    for fn in ('UnitCreate', 'libNtve_gf_CreateUnitsWithDefaultFacing', 'libNtve_gf_CreateUnitsAtPoint2'):
        for a, pos in calls(src, fn):
            if len(a) >= 4:
                tp = a[1].strip('"'); pl = pnum(a[3], pid)
                cnt = int(a[0]) if a[0].isdigit() else None
                creates.append((tp, pl, cnt, pos))
    p1c = [c for c in creates if c[1] == 1]
    spans = fn_spans(src)
    INIT = re.compile(r'Init|Intro|Start|Setup|Opening|Briefing|Begin|Cinematic', re.I)
    p1c_init = [c for c in p1c if INIT.search(fn_at(spans, c[3]))]; p1c_later = [c for c in p1c if not INIT.search(fn_at(spans, c[3]))]
    mil_c = lambda L: [c for c in L if not NEUTRALISH.search(c[0]) and not STRUCT.search(c[0]) and c[0] not in WORKERS and not HALLS.match(c[0])]
    sup_c = lambda L: round(sum(supply_of(c[0])[0] * (c[2] if c[2] else 1) for c in L), 1)
    n_c = lambda L: sum((c[2] if c[2] else 1) for c in L)
    R['p1_script_create_calls'] = len(p1c)
    R['p1_script_created_types'] = sorted({c[0] for c in p1c if not NEUTRALISH.search(c[0])})[:10]
    R['p1_script_created_halls_or_workers'] = sum(1 for c in p1c if HALL_STRICT.match(c[0]) or c[0] in WORKERS)
    R['p1_start_units'] = len(mil) + n_c(mil_c(p1c_init)); R['p1_start_supply'] = round(R['p1_placed_army_supply'] + sup_c(mil_c(p1c_init)), 1)
    R['p1_start_heroes'] = len([1 for u in mil if supply_of(u['type'])[0] == 0]) + len([1 for c in mil_c(p1c_init) if supply_of(c[0])[0] == 0])
    R['p1_reinforce_create_calls'] = len(mil_c(p1c_later)); R['p1_reinforce_units_min'] = n_c(mil_c(p1c_later)); R['p1_reinforce_supply_min'] = sup_c(mil_c(p1c_later))
    R['p1_reinforce_functions'] = sorted({fn_at(spans, c[3]) for c in mil_c(p1c_later)})[:10]
    own = [a for a, _ in calls(src, 'UnitSetOwner') if len(a) >= 2 and (pnum(a[1], pid) == 1)]
    R['p1_unit_ownership_gains_calls'] = len(own)
    mins = [int(a[3]) for a, _ in calls(src, 'PlayerModifyPropertyInt') if len(a) >= 4 and (pnum(a[0], pid) == 1) and 'c_playerPropMinerals' in a[1] and a[3].lstrip('-').isdigit()]
    R['p1_start_minerals_set'] = mins[0] if mins else None
    R['p1_tech_allow_calls'] = len([1 for a, _ in calls(src, 'TechTreeUnitAllow') if a and (pnum(a[0], pid) == 1)])
    R['resource_nodes_on_map'] = sum(1 for u in units if re.search(r'MineralField|Geyser|VespeneGeyser|RichMineral', u['type']))
    R['p1_economy_allow_calls'] = len([1 for fn in ('TechTreeUnitAllow', 'TechTreeAbilityAllow') for a, _ in calls(src, fn) if a and (pnum(a[0], pid) == 1) and re.search(r'SCV|Drone|Probe|CommandCenter|Hatchery|Nexus|Build|Larva', ''.join(a))])
    R['p1_build_abilities_enabled'] = len([1 for a_, _ in calls(src, 'TechTreeAbilityAllow') if len(a_) >= 3 and pnum(a_[0], pid) == 1 and a_[2].strip() == 'true' and re.search(r'Build\"|Train\"', a_[1]) and not re.search(r'Warp|Larva|Hallucination|Queen', a_[1])])
    R['p1_mineral_prop_calls'] = len([1 for a, _ in calls(src, 'PlayerModifyPropertyInt') if len(a) >= 4 and (pnum(a[0], pid) == 1) and 'c_playerPropMinerals' in a[1]])
    R['p1_structures_placed'] = sum(1 for u in p1 if STRUCT.search(u['type']) and not NEUTRALISH.search(u['type']))
    # --- enemy over the map
    en = [u for u in units if u['player'] in hostile]
    mob = [u for u in en if not STRUCT.search(u['type']) and not NEUTRALISH.search(u['type']) and not DEFENSE.search(u['type']) and u['type'] not in WORKERS]
    spec = [u for u in mob if supply_of(u['type'])[0] == 0]; mob_all = mob; mob = [u for u in mob if supply_of(u['type'])[0] > 0]
    R['enemy_zero_supply_mobile'] = len(spec); R['enemy_units'] = len(mob); R['enemy_supply'] = round(sum(supply_of(u['type'])[0] for u in mob), 1)
    R['enemy_unknown_supply_types'] = sorted({u['type'] for u in mob_all if not supply_of(u['type'])[1]})[:6]
    tc = {}
    for u in mob: tc[u['type']] = tc.get(u['type'], 0) + 1
    R['enemy_top_types'] = sorted(tc.items(), key=lambda kv: -kv[1])[:6]
    R['enemy_defenses'] = sum(1 for u in en if DEFENSE.search(u['type']) and not NEUTRALISH.search(u['type']))
    R['enemy_structures'] = sum(1 for u in en if STRUCT.search(u['type']) and not DEFENSE.search(u['type']))
    R['enemy_halls_placed'] = sum(1 for u in en if HALL_STRICT.match(u['type']))
    R['enemy_to_start_supply_ratio'] = round(R['enemy_supply'] / R['p1_start_supply'], 1) if R['p1_start_supply'] > 0 else None
    R['enemy_units_per_start_unit'] = round(R['enemy_units'] / R['p1_start_units'], 1) if R['p1_start_units'] > 0 else None
    
    # --- script
    fns = functions(src)
    trig = [n[:-5] for n in fns if n.startswith('gt_') and n.endswith('_Func')] or [n for n in fns if n.startswith('gt_')]
    R['triggers'] = len(trig)
    R['title_triggers_intro'] = [n[3:] for n in trig if re.match(r'gt_(Intro|Briefing|Opening)', n) and not re.search(r'Q$|Skip', n)][:3]
    R['has_intro_cinematic'] = bool(R['title_triggers_intro']) or any(re.match(r'gt_(Intro|Briefing|Opening)', n) for n in trig)
    R['has_outro_cinematic'] = any(re.search(r'Victory.*(Cinematic|Sequence)|VictoryAction|Outro|Epilogue', n) for n in trig)
    R['mid_cinematics'] = sum(1 for n in trig if re.search(r'Mid.*Cinematic|Cinematic\d|Cutscene', n))
    cine = [n for n in fns if re.search(r'(Intro|Briefing|Opening|Victory|Outro|Cinematic|Cutscene)', n) and n.startswith('gt_')]
    ntx = lambda body: len(re.findall(r'(?:SendTransmissionCampaign|TransmissionSend\w*|vsf_Say)\s*\(', body))
    tx_all = ntx(src) - (1 if 'void vsf_SayFrom' in src else 0) - len(re.findall(r'^\w+ libCamp_gf_SendTransmissionCampaign', src, re.M))
    tx_cine = sum(ntx(fns[n]) for n in cine)
    R['transmissions_total'] = max(tx_all, 0); R['transmissions_in_cinematics'] = tx_cine
    R['camera_shots'] = len(re.findall(r'CameraApplyInfo\(', src)) if not ours else len(re.findall(r'CameraPan|CameraApplyInfo|CameraSetTarget|CameraLookAt|vsf_Shot', src))
    objs = [a for a, _ in calls(src, 'ObjectiveCreate')]
    R['objectives_primary'] = sum(1 for a in objs if len(a) >= 4 and a[3] == 'true'); R['objectives_bonus'] = sum(1 for a in objs if len(a) >= 4 and a[3] == 'false')
    R['timer_creates'] = len(list(calls(src, 'TimerCreate'))) + len(re.findall(r'vsf_Countdown\w*\(', src)) - (1 if 'vsf_Countdown' in src and 'void vsf_Countdown' in src else 0)
    R['timer_windows'] = len(list(calls(src, 'TimerWindowCreate'))) + len(list(calls(src, 'TimerWindowSetTimer')))
    R['counters_progress_calls'] = len(re.findall(r'ObjectiveSetProgress|ObjectiveSetCounter|ObjectiveSetProgressText|vsf_CounterSet', src))
    R['alert_pings_calls'] = len(re.findall(r'PingLastCreated|UIAlertPoint|PingCreate|vsf_Ping\(', src))
    go = [(a, p) for a, p in calls(src, 'GameOver') if len(a) >= 2]
    R['gameover_defeat_calls'] = sum(1 for a, _ in go if 'Defeat' in ''.join(a)) + len(re.findall(r'libCamp_gf_\w*Defeat\w*\(|vsf_lost = true', src))
    R['gameover_victory_calls'] = sum(1 for a, _ in go if 'Victory' in ''.join(a))
    # defeat reasons by what their events watch
    dn = [n for n in trig if re.match(r'gt_Defeat', n) and n not in ('gt_Defeat', 'gt_DefeatCheat')]
    ev = {}
    for n in dn:
        body = fns.get(n + '_Init', '')
        e = sorted(set(re.findall(r'TriggerAddEvent(\w+)\(', body)))
        if e: ev[n[3:]] = e
    R['defeat_named_triggers'] = [n[3:] for n in dn][:12]
    R['defeat_trigger_events'] = ev
    R['objective_failed_triggers'] = len([n for n in trig if re.match(r'gt_Objective\w*Failed$', n)])
    R['defeat_hero_death'] = any(re.search(r'Dies|Dead|Destroyed|Incapacitated|Burninated|Killed|Stranded', n) for n in dn)
    R['reinforcement_triggers'] = [n[3:] for n in trig if re.search(r'Reinforc|Pickup|Recruit|Rescue|Merc|DropPod|Reward|Allies|JoinPlayer|Squad(Arrives|Joins)', n)][:14]
    R['reinforcement_trigger_count'] = len([n for n in trig if re.search(r'Reinforc|Pickup|Recruit|Rescue|Merc|DropPod|Reward|JoinPlayer', n)])
    R['stealth_detect_triggers'] = [n[3:] for n in trig if re.search(r'Stealth|Cloak|Detect|Alarm|Alert|Spotted|Sensor|Scanner|Radar|Security|Patrol|Sentry|Search|Spy|Scan|Camera|Sight|Hidden|Burrow', n)][:14]
    R['stealth_detect_trigger_count'] = len([n for n in trig if re.search(r'Stealth|Cloak|Detect|Alarm|Alert|Spotted|Sensor|Scanner|Radar|Security|Patrol|Sentry|Search|Spy|Scan', n)])
    R['revive_triggers_or_functions'] = sorted({m_ for m_ in re.findall(r'\b(?:gt|gf)_\w*(?:Revive|Resurrect)\w*', src) if not m_.endswith(('_Init', '_Func'))})[:5]
    R['revive_checkpoint_hits'] = len(re.findall(r'Revive|Resurrect|Checkpoint|SaveGame|AutoSave', src))
    R['cloak_calls'] = len(re.findall(r'c_unitStateCloaked|Cloak\w*\(', src)); R['vision_reveal_calls'] = len(re.findall(r'VisRevealArea|VisRevealerCreate|AutoRevealRegion', src))
    R['ai_script_controlled'] = len(re.findall(r'AISetUnitScriptControlled', src)); R['ai_waves'] = len(re.findall(r'AIAttackWaveSend|AIWaveSend|vsf_Wave\(|vsf_Push\(', src))
    R['invulnerable_calls'] = len(re.findall(r'c_unitStateInvulnerable|MakeUnitInvulnerable', src))
    R['light_fog_calls'] = len(re.findall(r'LightSetLighting|SetLighting|c_playerStateFog|ShowFog|SetFog|FogMask|GameSetLighting|LightLoad|libNtve_gf_SetLighting|SetDayNight|SetTimeOfDay|TimeOfDay', src))
    R['units_script_hero_abilities'] = len(re.findall(r'UnitAbilityAdd|TechTreeAbilityAllow|vsf_AbilityAdd', src))
    if ours:      # our scripts have no gt_ triggers: read cinematics, lines, counters and defeats from the vsf_ runtime names
        R['has_intro_cinematic'] = 'vsf_PlayCinematic_intro' in src; R['has_outro_cinematic'] = 'vsf_PlayCinematic_outro' in src
        R['mid_cinematics'] = 1 if 'vsf_PlayCinematic_mid' in src else 0
        ids = set(re.findall(r'"VSF_([A-Z]\d+b?)"', src)); R['transmissions_total'] = len(ids)
        R['transmissions_in_cinematics'] = len([i for i in ids if i[0] in 'CMO'])
        R['reinforcement_trigger_count'] = 1 if 'vsf_OnSpecDied' in src else 0; R['reinforcement_triggers'] = ['SpecimenFreed (Specimen tanks -> 2 Infestors)'] if 'vsf_OnSpecDied' in src else []
        R['stealth_detect_trigger_count'] = len(re.findall(r'vsf_Alarm\w+\(', src)) and 1
        R['defeat_named_triggers'] = ['vsf_lost: Venn dies', 'vsf_lost: all units dead', 'vsf_Expire_purge (log purge countdown)']
        R['revive_checkpoint_hits'] = 0; R['revive_triggers_or_functions'] = []; R['objective_failed_triggers'] = 0
    # --- doodads
    R['doodads'] = len(doods); R['doodad_types'] = len({d['type'] for d in doods})
    top = {}
    for d_ in doods: top[d_['type']] = top.get(d_['type'], 0) + 1
    R['doodad_top_type_share'] = round(max(top.values()) / len(doods), 2) if doods else None
    # --- terrain
    if xml is None: return R, None
    g, cw, ch, ramps, ts = block_grid(xml)
    R['map_cells'] = [cw, ch]; R['tileset'] = ts
    start = None
    sl = [p for p in points if re.search(r'Start Location|StartLoc', p['name']) and ('P1' in p['name'] or '1' in p['name'])] or [p for p in points if p['type'] == 'StartLoc']
    if sl: start = (sl[0]['x'], sl[0]['y'])
    elif p1: start = (statistics.median(u['x'] for u in p1), statistics.median(u['y'] for u in p1))
    elif units: start = (statistics.median(u['x'] for u in units), statistics.median(u['y'] for u in units))
    else: start = (cw / 2, ch / 2)
    R['start_source'] = 'start point' if sl else ('placed player units' if p1 else 'map median (no player units placed)')
    tw = true_walk_fn(d) if true_walk_fn else None
    M, free, comp, scale = terrain_metrics(g, cw, ch, ramps, units, points, hostile, start, true_walk=tw)
    R.update({'terrain_' + k: v for k, v in M.items()})
    R['doodads_per_100_inner_cells'] = round(100.0 * len(doods) / max(M['cells_inner'], 1), 2)
    # --- enemy coverage and path length
    tg = [(u['x'], u['y']) for u in mob_all + [e for e in en if DEFENSE.search(e['type'])]]
    if tg:
        pts = np.array(tg) / scale
        R['enemy_units_per_100_free_cells'] = round(100.0 * len(mob) / max(M['cells_free_all'], 1), 2)
        yy, xx = np.nonzero(free)
        if len(xx):
            samp = np.random.default_rng(1).choice(len(xx), size=min(4000, len(xx)), replace=False)
            sx_, sy_ = xx[samp], yy[samp]
            dmin = np.min(np.hypot(sx_[:, None] - pts[None, :, 0], sy_[:, None] - pts[None, :, 1]), axis=1) * scale
            R['free_share_within_10_of_an_enemy'] = round(float((dmin <= 10).mean()), 3)
            R['free_share_within_16_of_an_enemy'] = round(float((dmin <= 16).mean()), 3)
        geo = geodesic(comp, scale, start, tg)
        ok = [v for v in geo if v is not None]
        R['enemy_targets_reachable_share'] = round(len(ok) / len(geo), 2)
        # sweep estimate over enemy groups: clusters of 3+ enemy units within 8 cells, nearest-neighbour tour in straight lines
        P = np.array(tg); lab_c = -np.ones(len(P), int); nc = 0
        for i in range(len(P)):
            if lab_c[i] >= 0: continue
            stack = [i]; lab_c[i] = nc
            while stack:
                j = stack.pop(); near = np.nonzero((np.hypot(*(P - P[j]).T) < 8.0) & (lab_c < 0))[0]
                lab_c[near] = nc; stack += list(near)
            nc += 1
        groups = [P[lab_c == c] for c in range(nc) if (lab_c == c).sum() >= 3]
        R['enemy_groups_ge3'] = len(groups); R['enemy_group_median_size'] = int(np.median([len(x) for x in groups])) if groups else 0
        R['enemy_groups_per_1000_free_cells'] = round(1000.0 * len(groups) / max(M['cells_free_all'], 1), 2)
        if groups:
            cen = [x.mean(0) for x in groups]; cur = np.array(start, float); left = list(range(len(cen))); tour = 0.0
            while left:
                j = min(left, key=lambda i: np.hypot(*(cen[i] - cur))); tour += float(np.hypot(*(cen[j] - cur))); cur = cen[j]; left.remove(j)
            R['sweep_tour_straight_cells'] = round(tour, 0); R['sweep_tour_walk_time_s'] = round(tour / SPEED, 0)
        if ok:
            R['path_to_farthest_enemy_cells'] = round(max(ok), 0); R['path_to_median_enemy_cells'] = round(float(np.median(ok)), 0)
            R['walk_time_to_farthest_s'] = round(max(ok) / SPEED, 0)
    # hero abilities (the placed or created hero-like unit with 0 supply and at least one non-stock ability)
    cand = [u['type'] for u in mil] + [c[0] for c in p1c]
    heroes = []
    for tname in dict.fromkeys(cand):
        sp, known = supply_of(tname)
        ab = [a for a in abilities_of(tname) if a not in STOCK_ABILS]
        if known and sp == 0 and ab and not NEUTRALISH.search(tname): heroes.append((tname, len(ab)))
    R['hero_units'] = heroes[:4]
    return R, (units, comp, scale)

def true_walk_ours(d):
    """Our maps: walkable ground (levels, height steps, no-pathing paint) at cell resolution."""
    from sc2forge import reader, analysis as A
    mp = d.rstrip('/')
    for cand in (mp.replace('_components', '') + '.SC2Map', mp):
        if cand.endswith('.SC2Map') and os.path.exists(cand): mp = cand; break
    m = reader.read_map(mp); mi = m.mapinfo(); lv, hg = m.heightmap(); w = A.walkable(lv, hg)
    L, B, R_, T = [int(round(v)) for v in mi['playable']]
    pl = np.zeros(w.shape, bool); pl[B:T, L:R_] = True
    pnp = m.files.get('CellAttribute_Pnp')
    if pnp:
        import struct
        arr = np.frombuffer(pnp[4:], np.uint8)
        if arr.size == w.shape[0] * w.shape[1]: w = w & ~(arr.reshape(w.shape) > 0)
    return w & pl

def ours_level_breakdown(d):
    """Our maps only (heights and levels are known): walkable share per cliff level and, per level, the share in corridors
    narrower than 12 cells, the share open 24+ wide, and the median distance to the nearest wall (cells)."""
    from sc2forge import reader, analysis as A
    mp = d.rstrip('/').replace('_components', '') + '.SC2Map'
    m = reader.read_map(mp); lv, hg = m.heightmap(); cl = A.cell_levels(lv); walk = true_walk_ours(d)
    dt = ndi.distance_transform_edt(walk); out = {}
    for k in sorted(int(v) for v in np.unique(cl[walk])):
        msk = walk & (cl == k)
        if msk.sum() < 100: continue
        o12 = ndi.binary_opening(walk, structure=np.ones((13, 13))) & msk; o24 = ndi.binary_opening(walk, structure=np.ones((25, 25))) & msk
        out['level_%d' % k] = {'share_of_walkable': round(float(msk.sum() / walk.sum()), 3), 'cells': int(msk.sum()),
                              'share_in_corridors_lt12': round(1.0 - float(o12.sum() / msk.sum()), 3), 'share_open_ge24_wide': round(float(o24.sum() / msk.sum()), 3),
                              'median_dist_to_wall_cells': round(float(np.median(dt[msk])), 1)}
    return out

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--ref', default=REF_DEFAULT); ap.add_argument('--ours', nargs='*', default=[]); ap.add_argument('--json'); ap.add_argument('--all', action='store_true')
    a = ap.parse_args()
    res = []
    for d in sorted(glob.glob(a.ref + '/**/*.sc2map', recursive=True)):
        if not (os.path.exists(os.path.join(d, 'MapScript.galaxy')) and os.path.exists(os.path.join(d, 't3Terrain.xml'))): continue
        if re.search(r'story|tutorial|arcade', os.path.basename(d)): continue
        try: R, _ = analyse(d)
        except Exception as e: print('ERR', d, repr(e)); continue
        R['source'] = 'blizzard'; res.append(R)
    for d in a.ours:
        R, _ = analyse(d, ours=True, true_walk_fn=None); R['source'] = 'ours (cliff-grid method, same as Blizzard)'; res.append(R)
        R2, _ = analyse(d, ours=True, true_walk_fn=true_walk_ours); R2['id'] = R2['id'] + ' (true pathing)'; R2['source'] = 'ours (true walkable cells, no-pathing paint)'
        try: R2['level_breakdown'] = ours_level_breakdown(d)
        except Exception as e: R2['level_breakdown'] = repr(e)
        res.append(R2)
    for R in res:
        R['classified'] = classify(R)
    if a.json: json.dump(res, open(a.json, 'w'), indent=1)
    for R in res:
        if a.all or R['classified'] != 'base/economy mission' or R['source'] != 'blizzard': print('%-13s %-26s %-28s H%d W%d sw%d M%s nodes%d allow%d st%d | army %5s en %4s/%6s free %s' % (R['id'], R['title'][:26], R['classified'], R['p1_halls_placed'], R['p1_workers_placed'], R['p1_script_created_halls_or_workers'], R['p1_start_minerals_set'], R['resource_nodes_on_map'], R['p1_economy_allow_calls'], R['p1_structures_placed'], R['p1_placed_army_supply'], R['enemy_units'], R['enemy_supply'], R.get('terrain_free_share_of_map')))

def classify(R):
    """Tiers, from the data of the mission itself:
    'no-base hero/squad' - the player owns no town hall and no worker (placed or created by script), the script never enables
                           building abilities for him and sets no start minerals above 0;
    'no town hall, resources' - same, but start minerals above 0 are set (mercenary or salvage economy, not a base);
    'base/economy mission' - anything else."""
    if R['p1_halls_placed'] or R['p1_workers_placed'] or R['p1_script_created_halls_or_workers'] or R['p1_build_abilities_enabled']: return 'base/economy mission'
    if (R['p1_start_minerals_set'] or 0) > 0: return 'no town hall, resources'
    return 'no-base hero/squad'

if __name__ == '__main__': main()
