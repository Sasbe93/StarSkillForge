"""All StarSkillForge checks. Each check is registered with its rule ids and proof level and returns a list of
(status, message) with status PASS, WARN or FAIL. A crashing check counts as FAIL (run_all.py).

Proof levels (docs/quality-system.md): structural = compares archive content with editor-saved Blizzard maps;
static = analyses script/layout/audio without running the game. Nothing here proves the editor or game accepts a map."""
import collections, os, re, struct, sys, json, math, glob, hashlib, subprocess, tempfile, html
import xml.etree.ElementTree as ET
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'lib'))
import numpy as np
from sc2forge import reader, analysis as A, components, provenance as PV

REGISTRY = {}   # name -> dict(fn, rules, level, scope)

def check(name, rules, level, scope='map', kinds=('mission', 'ladder')):
    def deco(fn):
        REGISTRY[name] = dict(fn=fn, rules=rules, level=level, scope=scope, kinds=kinds); return fn
    return deco

MEASURE = json.load(open(os.path.join(ROOT, 'data', 'ladder_measurements.json')))['summary']
TOWNHALLS = {'CommandCenter': 15, 'OrbitalCommand': 15, 'PlanetaryFortress': 15, 'Hatchery': 6, 'Lair': 6, 'Hive': 6, 'Nexus': 15}
SUPPLY = {'SupplyDepot': 8, 'SupplyDepotLowered': 8, 'Overlord': 8, 'Overseer': 8, 'Pylon': 8}
WORKERS = {'SCV': 1, 'Drone': 1, 'Probe': 1}
UNIT_SUPPLY = {'SCV': 1, 'Drone': 1, 'Probe': 1, 'Marine': 1, 'Marauder': 2, 'Reaper': 1, 'Hellion': 2, 'SiegeTank': 3, 'Zergling': 0.5,
               'Roach': 2, 'Hydralisk': 2, 'Queen': 2, 'Zealot': 2, 'Stalker': 2, 'Adept': 2, 'Sentry': 2,
               'Baneling': 0.5, 'Ravager': 3, 'LurkerMP': 3, 'Infestor': 2, 'SwarmHostMP': 3, 'Ultralisk': 6, 'Mutalisk': 2, 'Corruptor': 2,
               'BroodLord': 4, 'Viper': 3, 'Ghost': 2, 'HellionTank': 2, 'Cyclone': 3, 'Thor': 6, 'WidowMine': 2, 'Medivac': 2,
               'VikingFighter': 2, 'Liberator': 3, 'Raven': 2, 'Banshee': 3, 'Battlecruiser': 6}
TEMPLATE_NAMES = ['CombatGroup', 'Curriculum', 'Teaches attacking', 'MoveToBeacon', 'CollectMineralShards', 'FindAndDefeat',
                  'DefeatRoaches', 'DefeatZerglings', 'BuildMarines', 'CollectMineralsAndGas', 'Melee Template']

class Ctx:
    """Everything a check may read: the map, its folder (brief, self-review), the manifest."""
    def __init__(self, map_path):
        self.path = map_path; self.dir = os.path.dirname(os.path.abspath(map_path))
        self.map = reader.read_map(map_path); self.files = self.map.files
        mf = reader.forge_file(self.files, 'manifest.json'); self.manifest = json.loads(mf) if mf else {}
        self.kind = self.manifest.get('kind') or ('mission' if b'vsf_MissionInit' in self.files.get('MapScript.galaxy', b'') else 'ladder')
        self.script = self.files.get('MapScript.galaxy', b'').decode('utf-8', 'replace')
        self.mi = self.map.mapinfo()
        self.objs = []
        for o in self.map.objects():
            pos = [float(v) for v in o.get('Position', '0,0,0').split(',')]
            self.objs.append(dict(tag=o.tag, type=o.get('UnitType') or o.get('Type') or '', x=pos[0], y=pos[1], z=pos[2] if len(pos) > 2 else 0,
                                  player=o.get('Player'), id=o.get('Id'), el=o))
        self.units = [o for o in self.objs if o['tag'] == 'ObjectUnit']; self.doodads = [o for o in self.objs if o['tag'] == 'ObjectDoodad']
        self.res = [u for u in self.units if A.is_mineral(u['type']) or A.is_geyser(u['type'])]
        # mineral walls (Thunderbird, World of Sleepers, Persephone: MineralField450 with Resources 5-10) are not bases
        self.walls = [u for u in self.res if u['type'] in ('MineralField450', 'MineralField10') and int(u['el'].get('Resources') or 1000) <= 100]
    def pnp(self):
        """Cells painted unpathable (CellAttribute_Pnp) as bool [y, x], or None when the map paints none."""
        b = self.files.get('CellAttribute_Pnp'); W, H = self.mi['width'], self.mi['height']
        return np.frombuffer(b[4:4 + W * H], np.uint8).reshape(H, W) > 0 if b and len(b) >= 4 + W * H else None
    def text(self, name):
        p = os.path.join(self.dir, name); return open(p, encoding='utf-8').read() if os.path.exists(p) else None
    def brief(self):
        t = self.text('Design_Brief.md')
        if t is None: return None
        d = {}
        for line in t.splitlines():
            m = re.match(r'^([A-Z_]+):\s*(.*)$', line.strip())
            if m: d[m.group(1)] = m.group(2).strip()
        return d

def P(msg): return ('PASS', msg)
def F(msg): return ('FAIL', msg)
def W(msg): return ('WARN', msg)

# ------------------------------------------------------------------ editor structure
REQUIRED = ['ComponentList.SC2Components', 'DocumentHeader', 'DocumentInfo', 'MapInfo', 'Objects', 'Regions', 'Triggers', 'MapScript.galaxy',
            't3Terrain.xml', 't3HeightMap', 't3SyncHeightMap', 't3SyncCliffLevel', 't3CellFlags', 't3TextureMasks', 't3SyncTextureInfo',
            'Preload.xml', 'enUS.SC2Data\\LocalizedData\\GameStrings.txt']

@check('editor_structure', ['EDITOR-01', 'EDITOR-02', 'EDITOR-03', 'EDITOR-04', 'EDITOR-05'], 'structural')
def editor_structure(c):
    out = []
    miss = [f for f in REQUIRED if f not in c.files]
    out.append(F('missing components: %s' % ', '.join(miss)) if miss else P('all %d required components present' % len(REQUIRED)))
    bad = []
    for name, code in components.VERSION_CODES.items():
        v = c.files.get(name + '.version')
        if v is None or len(v) != 44 or v[:4] != b'cdes' or v[4:8] != code[::-1].encode(): bad.append(name + '.version')
    out.append(F('missing or wrong .version files: %s' % ', '.join(bad)) if bad else P('all 8 .version files present with correct type codes'))
    defined = {p['id'] for p in c.mi['players']}
    owners = {int(u['player']) for u in c.units if u['player'] is not None}
    und = sorted(owners - defined)
    out.append(F('objects owned by players not defined in MapInfo: %s' % und) if und else P('every object owner is a MapInfo player'))
    starts = {int(o['id']) for o in c.objs if o['tag'] == 'ObjectPoint' and o['type'] == 'StartLoc'}
    dang = [p['id'] for p in c.mi['players'] if p['start_loc'] and p['start_loc'] not in starts]
    out.append(F('MapInfo players reference missing start locations: %s' % dang) if dang else P('all MapInfo start locations exist'))
    neut = [u['type'] for u in c.res if u['player'] is not None]
    out.append(F('%d resources carry a Player attribute (neutral objects must not)' % len(neut)) if neut else P('resources carry no Player attribute'))
    ids = [int(o['id']) for o in c.objs]
    dup = len(ids) - len(set(ids)); small = sum(1 for i in ids if i < 1000)
    if dup or (ids and small > len(ids) * 0.2): out.append(F('object ids not unique random 32-bit values (%d duplicates, %d small sequential ids)' % (dup, small)))
    else: out.append(P('object ids unique random 32-bit'))
    return out

@check('template_leftovers', ['EDITOR-06'], 'structural')
def template_leftovers(c):
    out = []; gs = {}
    for l in c.files.get('enUS.SC2Data\\LocalizedData\\GameStrings.txt', b'').decode('utf-8', 'replace').splitlines():
        if '=' in l: k, v = l.split('=', 1); gs[k] = v
    dh = c.files.get('DocumentHeader', b'').decode('latin-1')
    name = gs.get('DocInfo/Name', '')
    if not name: out.append(F('GameStrings has no DocInfo/Name'))
    elif name.encode('utf-8').decode('latin-1') not in dh: out.append(F('DocumentHeader does not carry this map\'s name "%s" (template header copied?)' % name))
    else: out.append(P('DocumentHeader names this map'))
    blob = dh + json.dumps(gs) + c.files.get('Triggers', b'').decode('utf-8', 'replace')[:20000]
    hits = [t for t in TEMPLATE_NAMES if t in blob]
    out.append(F('template leftovers found: %s' % hits) if hits else P('no known template names'))
    tiles = json.load(open(os.path.join(ROOT, 'tools', 'lib', 'sc2forge', 'data', 'tilesets.json')))
    lights = {v['lighting'] for v in tiles.values() if v['lighting']}
    ts = re.search(r'tileSet="([^"]+)"', c.map.terrain_xml()); ts = ts.group(1) if ts else ''
    if c.mi['lighting'] not in lights and c.mi['lighting'] != ts:
        out.append(F('MapInfo lighting "%s" is neither a known lighting id nor the terrain tileset "%s"' % (c.mi['lighting'], ts)))
    else: out.append(P('lighting "%s" fits the tileset' % c.mi['lighting']))
    return out

@check('triggers_persist', ['EDITOR-07'], 'structural')
def triggers_persist(c):
    try: root = ET.fromstring(c.files.get('Triggers', b''))
    except ET.ParseError as e: return [F('Triggers is not valid XML: %s' % e)]
    code = '\n'.join(html.unescape(sc.text or '') for sc in root.iter('ScriptCode'))
    if not root.findall('.//Element[@Type="Trigger"]'): return [F('Triggers has no trigger element; logic would be lost on an editor save')]
    fns = set(re.findall(r'^\s*(?:void|bool|int|unit|string|text|fixed|point)\s+(vsf_\w+|gf_\w+)\s*\(', c.script, re.M))
    lost = sorted(f for f in fns if f not in code)
    if lost: return [F('functions only in MapScript.galaxy, not in Triggers (lost on editor save): %s' % ', '.join(lost[:8]))]
    return [P('all %d script functions are stored in editor-visible trigger data' % len(fns))]

def _ext(*parts):
    return os.path.join(ROOT, 'external', *parts)

def galaxy_illegal_escapes(script):
    """Illegal escape sequences in Galaxy string literals, as (line, escape).

    Galaxy rejects e.g. "Assets\\Textures\\x.dds" (single backslashes) at script
    load - the whole script fails, so no cinematic/objectives/test run - while
    plaxtony type-checking passes it. Valid escapes: \\\\ \\" \\n \\t \\r.
    Asset paths in Galaxy strings need doubled backslashes or forward slashes.
    """
    out = []
    i, n, line = 0, len(script), 1
    while i < n:
        ch = script[i]
        if ch == '\n':
            line += 1; i += 1; continue
        if script.startswith('//', i):
            j = script.find('\n', i); i = n if j < 0 else j; continue
        if script.startswith('/*', i):
            j = script.find('*/', i + 2); seg = script[i:n if j < 0 else j + 2]
            line += seg.count('\n'); i += len(seg); continue
        if ch == '"':
            i += 1
            while i < n and script[i] != '"':
                if script[i] == '\n':
                    line += 1; i += 1; continue
                if script[i] == '\\':
                    esc = script[i + 1] if i + 1 < n else ''
                    if esc not in '\\"ntr':
                        out.append((line, '\\' + esc))
                    i += 2; continue
                i += 1
            i += 1; continue
        i += 1
    return out

@check('galaxy_script', ['EDITOR-08'], 'static')
def galaxy_script(c):
    bad_esc = galaxy_illegal_escapes(c.script)
    if bad_esc:
        return [F('Galaxy illegal escape sequence %s at MapScript.galaxy line %d: script load fails in game '
                  '(no cinematic/objectives/test run); double the backslashes in asset paths or use forward slashes (EDITOR-08)'
                  % (esc, ln)) for ln, esc in bad_esc[:6]]
    plax = os.environ.get('VSF_PLAXTONY') or _ext('plaxtony', 'node_modules', 'plaxtony')
    libs = os.environ.get('VSF_TRIGGERLIBS') or _ext('TriggerLibs')
    if not (os.path.isdir(plax) and os.path.isdir(libs)):
        return [F('Galaxy checker not installed (run python3 tools/sc2/fetch_external.py or set VSF_PLAXTONY/VSF_TRIGGERLIBS)')]
    script = c.script
    mod = c.manifest.get('mod') or {}
    if mod.get('library') and mod.get('library_src'):
        # a map on a StarSkillForge mod includes the mod's TriggerLib; the checker cannot open the .SC2Mod, so the
        # library source from the repo is inlined (and checked together with the map code)
        inc = 'include "%s"' % mod['library']; src = os.path.join(ROOT, mod['library_src'])
        if inc in script:
            if not os.path.exists(src): return [F('map includes %s but the library source %s is missing' % (mod['library'], mod['library_src']))]
            script = script.replace(inc, open(src).read().replace('include "TriggerLibs/NativeLib"', ''), 1)
    with tempfile.NamedTemporaryFile('w', suffix='.galaxy', delete=False) as t: t.write(script)
    r = subprocess.run(['node', os.path.join(HERE, 'galaxy', 'gcheck.js'), plax, libs, t.name], capture_output=True, text=True, timeout=300)
    os.unlink(t.name)
    errs = [l for l in r.stdout.splitlines() if ' ERROR ' in l]
    if r.returncode != 0 or errs: return [F('Galaxy errors: ' + '; '.join(errs[:6]) or r.stderr[-300:])]
    return [P('MapScript.galaxy%s has 0 errors against Blizzard natives (plaxtony)' % (' + mod library %s' % mod['library'] if script != c.script else ''))]

# ------------------------------------------------------------------ liquid
CWATER = {'liberty': ['Agria', 'Avernus', 'BelShir', 'BraxisAlpha', 'Char', 'Haven', 'HavenCreep', 'Korhal', 'MarSara', 'Meinhoff', 'PortZion',
                      'Redstone', 'Shakuras', 'Tarsonis', 'Xil', 'ZhakulDas'],
          'swarm': ['Albion', 'Char2', 'Helios', 'Niflheim', 'CharAcid', 'ZerusPool'], 'void': ['AiurCreep']}   # CWater ids per stock mod
STOCK_WATER = json.load(open(os.path.join(ROOT, 'tools', 'lib', 'sc2forge', 'data', 'cwater_heights.json')))['heights']
FLOOD_CELLS = 16         # tolerance for cliff-edge cells (King's Cove has 4)
FLOOD_DEPTH = 0.6        # visible water over WALKABLE ground deeper than this floods the floor (a shallow pool is 0.06-0.32 on Odyssey)
@check('water_layer', ['GEN-WATER-01'], 'structural')
def water_layer(c):
    """Liquid (t3Water), rendered-water rule: every record names a stock CWater of the multiplayer stack and its rectangle
    is 8-aligned inside the map; the surface heights come from a real XML parser (map WaterData first, then the stock
    layers following parent=, then the default 9.0; self-closing entries carry no height - the old regex gave Ephemeron's
    4.0 to the wrong id and invented 19 % 'shallow' water); the layer must SHOW water somewhere (surface above the mean
    of a cell's corners inside a rectangle), and visible water over walkable ground must stay shallow (<= 0.6 deep),
    otherwise it floods the floor. Reports visible, shallow and deep shares."""
    d = c.files.get('t3Water')
    if not d: return [P('no liquid layer')]
    if d[:4] != b'WATR' or len(d) < 32: return [F('t3Water has no WATR header')]
    n = struct.unpack_from('<I', d, 8)[0]
    if n == 0: return [P('no liquid surfaces')]
    if len(d) != 32 + 56 * n: return [F('t3Water size %d does not match %d records' % (len(d), n))]
    known = {x for v in CWATER.values() for x in v}; W, H = c.mi['width'], c.mi['height']; out = []
    sys.path.insert(0, os.path.join(ROOT, 'tools')); import measure_liquid as ML
    # a CWater the map defines itself (Blizzard: Odyssey Shakuras2, Boardwalk Avernus2) is valid; its height is resolved below
    mapw = ML.parse_water(c.files.get('Base.SC2Data\\GameData\\WaterData.xml', b''))[0]
    for i in range(n):
        o = 32 + 56 * i; wid = d[o:o + 16].split(b'\0')[0].decode('latin-1'); x0, y0, x1, y1 = struct.unpack_from('<4f', d, o + 40)
        if wid not in known and wid not in mapw: out.append(F('liquid record %d: unknown CWater %s' % (i, wid)))
        if any(v % 8 for v in (x0, y0, x1, y1)) or not (0 <= x0 < x1 <= W and 0 <= y0 < y1 <= H): out.append(F('liquid record %d: rectangle %s not 8-aligned inside the map' % (i, (x0, y0, x1, y1))))
    if out: return out
    r = ML.measure_files(c.map)
    surf = ', '.join('%s %.2f' % kv for kv in sorted(r['surface'].items()))
    if r['liquid_share'] <= 0: return [F('liquid layer shows no water: every surface (%s) lies below the terrain of its rectangles (invisible water)' % surf)]
    flood = r['shallow_mask'] & (r['depth'] > FLOOD_DEPTH)
    if int(flood.sum()) > FLOOD_CELLS: return [F('visible water floods %d walkable cells deeper than %.1f (surfaces %s): the surface lies above the floor, not a shallow pool' % (int(flood.sum()), FLOOD_DEPTH, surf))]
    return [P('%d liquid rectangles (%s): visible water %.1f %% of the playable area (shallow walkable %.1f %%, deep %.1f %%)'
              % (n, surf, 100 * r['liquid_share'], 100 * r['shallow_liquid_share'], 100 * r['open_liquid_share']))]

# ------------------------------------------------------------------ resources and layout
@check('resources_playable', ['GEN-RES-01', 'MIS-OBJ-02'], 'structural')
def resources_playable(c):
    L, B, R, T = c.mi['playable']; bad = []
    for u in c.res:
        if not (L + 3 <= u['x'] <= R - 3 and B + 3 <= u['y'] <= T - 3): bad.append('%s at %.1f,%.1f' % (u['type'], u['x'], u['y']))
    try:
        for reg in ET.fromstring(c.files.get('Regions', b'<Regions/>')).iter('quad'):
            x0, y0, x1, y1 = [float(v) for v in reg.get('value').split(',')]
            if x0 < L or y0 < B or x1 > R or y1 > T: bad.append('region %s' % reg.get('value'))
    except ET.ParseError: bad.append('Regions not valid XML')
    return [F('outside the playable area (+3 margin): ' + '; '.join(bad[:6]))] if bad else [P('%d resources and all regions inside the playable area' % len(c.res))]

def _foot(t): return (3, 3) if A.is_geyser(t) else (2, 1)

@check('geyser_clearance', ['GEN-RES-02'], 'structural')
def geyser_clearance(c):
    bad = []
    for r in c.res:
        fw, fh = _foot(r['type'])
        for d in c.doodads:
            if abs(d['x'] - r['x']) < fw / 2 + 1.0 and abs(d['y'] - r['y']) < fh / 2 + 1.0: bad.append('%s on %s at %.1f,%.1f' % (d['type'], r['type'], r['x'], r['y']))
        for u in c.units:
            if u is r: continue
            if A.is_mineral(u['type']) or A.is_geyser(u['type']):
                ow, oh = _foot(u['type'])
                if A.overlaps(r['x'], r['y'], fw, fh, u['x'], u['y'], ow, oh): bad.append('%s overlaps %s at %.1f,%.1f' % (u['type'], r['type'], r['x'], r['y']))
    return [F('blocked resources: ' + '; '.join(sorted(set(bad))[:6]))] if bad else [P('no doodad or resource overlaps a mineral or geyser footprint')]

def _bases(c):
    clusters = A.cluster_resources([u for u in c.res if u not in c.walls]); out = []
    halls = [u for u in c.units if u['type'] in TOWNHALLS]
    starts = [(o['x'], o['y']) for o in c.objs if o['tag'] == 'ObjectPoint' and o['type'] == 'StartLoc']
    for cl in clusters:
        cx = np.mean([u['x'] for u in cl]); cy = np.mean([u['y'] for u in cl])
        near = [(h['x'], h['y']) for h in halls if math.hypot(h['x'] - cx, h['y'] - cy) < 12] + [s for s in starts if math.hypot(s[0] - cx, s[1] - cy) < 12]
        spot = near[0] if near else A.hall_spot(cl)
        out.append((cl, spot))
    return out

@check('base_layout', ['GEN-RES-03', 'MIS-NOBASE-01'], 'structural')
def base_layout(c):
    out = []; md = MEASURE['mineral_dist']; gd = MEASURE['geyser_dist']
    for cl, spot in _bases(c):
        mins = [u for u in cl if A.is_mineral(u['type'])]; gys = [u for u in cl if A.is_geyser(u['type'])]
        tag = 'base near %.0f,%.0f' % (np.mean([u['x'] for u in cl]), np.mean([u['y'] for u in cl]))
        if spot is None: out.append(F('%s: no legal town hall spot (3-cell gap to resources)' % tag)); continue
        dm = [math.hypot(u['x'] - spot[0], u['y'] - spot[1]) for u in mins]; dg = [math.hypot(u['x'] - spot[0], u['y'] - spot[1]) for u in gys]
        probs = []
        if not 6 <= len(mins) <= 10: probs.append('%d mineral fields' % len(mins))
        if len(gys) not in (1, 2): probs.append('%d geysers' % len(gys))
        if dm and (min(dm) < md['min'] - 0.2 or max(dm) > md['p95'] + 0.6): probs.append('mineral distance %.1f-%.1f (measured %.1f-%.1f)' % (min(dm), max(dm), md['min'], md['p95']))
        if dg and (min(dg) < gd['min'] - 0.2 or max(dg) > gd['p95'] + 0.6): probs.append('geyser distance %.1f-%.1f (measured %.1f-%.1f)' % (min(dg), max(dg), gd['min'], gd['p95']))
        out.append(F('%s: %s' % (tag, ', '.join(probs))) if probs else P('%s: standard layout' % tag))
    nb = _no_base_mode(c)
    if nb is None: return out or [F('no bases found')]
    if nb[0]: return out + [F(nb[0])]
    return out + [P('NO_BASE mode (brief): %s; every resource cluster still checked strictly (%d)' % (nb[1][:80], len(out)))]

NO_BASE_HALLS = ('CommandCenter', 'CommandCenterFlying', 'OrbitalCommand', 'PlanetaryFortress', 'Hatchery', 'Lair', 'Hive', 'Nexus')
NO_BASE_WORKERS = ('SCV', 'Drone', 'Probe', 'MULE')
def _no_base_mode(c):
    """No-base missions (infiltration, hero runs: Hollin Reach). Enabled ONLY by the brief line
    `NO_BASE: <reason of at least 8 words>` on a mission. Returns None when not declared, else (error or '', reason).
    It never weakens another check: it only lets base_layout accept a map without resource bases, and it FAILS when the
    reason is missing or short, when the map is not a mission, or when any user player still starts with a town hall or
    workers (then the mission has a base and must lay it out properly)."""
    b = c.brief() or {}
    if 'NO_BASE' not in b: return None
    why = b['NO_BASE'].strip()
    if c.kind != 'mission': return ('NO_BASE is only allowed on missions (this map is %s)' % c.kind, why)
    if len(re.findall(r'[A-Za-z]{2,}', why)) < 8: return ('NO_BASE needs a real reason of at least 8 words in the brief, got "%s"' % why, why)
    users = {str(p['id']) for p in c.manifest.get('players', []) if p.get('control') == 'user'}
    own = [u for u in c.units if u['player'] in users and (u['type'] in NO_BASE_HALLS or u['type'] in NO_BASE_WORKERS)]
    if own: return ('NO_BASE declared but the player starts with %s at %.0f,%.0f (a base mission needs a laid-out base)' % (own[0]['type'], own[0]['x'], own[0]['y']), why)
    return ('', why)

# ------------------------------------------------------------------ terrain
@check('terrain_quality', ['GEN-TER-01', 'GEN-TER-02', 'GEN-TER-03', 'GEN-TER-04', 'GEN-TER-05'], 'static')
def terrain_quality(c):
    out = []; lv, hg = c.map.heightmap(); cl = A.cell_levels(lv); L, B, R, T = c.mi['playable']
    play = np.zeros(cl.shape, bool); play[B:T, L:R] = True; cells = play.sum()
    shares = {int(k): float(((cl == k) & play).sum()) / cells for k in np.unique(cl[play])}
    walk_lv = [k for k, v in shares.items() if k >= 1 and v >= 0.02]
    out.append(F('only %d walkable cliff levels (need >= 3)' % len(walk_lv)) if len(walk_lv) < 3 else P('%d walkable cliff levels' % len(walk_lv)))
    big = max(shares[k] for k in walk_lv) if walk_lv else 1.0; mx = MEASURE['largest_level_share']['max']
    out.append(F('one level covers %.0f %% of the playable area (measured max %.0f %%)' % (big * 100, mx * 100)) if big > mx + 0.01 else P('largest level share %.2f' % big))
    nr = len(c.map.ramps()); need = 4 if c.kind == 'mission' else int(MEASURE['ramps']['p10'])
    out.append(F('%d ramps (need >= %d)' % (nr, need)) if nr < need else P('%d ramps' % nr))
    hs = float(hg[B:T + 1, L:R + 1].std()); hmin = MEASURE['height_std']['min']
    out.append(F('height std %.2f below measured minimum %.2f' % (hs, hmin)) if hs < hmin else P('height std %.2f' % hs))
    dd = 100.0 * len(c.doodads) / cells; dmin = MEASURE['doodads_per_100_cells']['min']; types = len({d['type'] for d in c.doodads})
    out.append(F('%.1f doodads per 100 playable cells (measured minimum %.1f)' % (dd, dmin)) if dd < dmin else P('%.1f doodads per 100 cells' % dd))
    out.append(F('only %d doodad types (need >= 10)' % types) if types < 10 else P('%d doodad types' % types))
    rt = c.files.get('t3SyncTextureInfo', b'')
    if rt[:4] == b'RTXT':
        W, H = c.mi['width'], c.mi['height']; arr = np.frombuffer(rt[-8 * W * H:], '<u4')[0::2]
        used = [k for k, n in zip(*np.unique(arr, return_counts=True)) if n >= 0.01 * W * H]
        out.append(F('only %d textures cover >= 1 %% of the map (need >= 4)' % len(used)) if len(used) < 4 else P('%d textures painted' % len(used)))
    else: out.append(F('t3SyncTextureInfo missing'))
    return out

# ------------------------------------------------------------------ missions: difficulty, AI, voice, briefing, triggers, waves
@check('difficulty', ['MIS-DIFF-01', 'MIS-DIFF-02'], 'static', kinds=('mission',))
def difficulty(c):
    out = []; s = c.script
    names = all(re.search(r'"%s"' % n, s) for n in ('Easy', 'Normal', 'Hard', 'Brutal'))
    dialog = 'DialogCreate' in s and 'TriggerAddEventDialogControl' in s and 'MapInit' in s
    out.append(P('difficulty dialog with Easy/Normal/Hard/Brutal') if names and dialog else F('no four-level difficulty dialog (Easy, Normal, Hard, Brutal) at mission start'))
    d = c.manifest.get('difficulty')
    if d:
        ai = [d['ai'][k] for k in ('easy', 'normal', 'hard', 'brutal')]; sc = [d['scale'][k] for k in ('easy', 'normal', 'hard', 'brutal')]
        ok = all(a < b for a, b in zip(ai, ai[1:])) or all(a < b for a, b in zip(sc, sc[1:]))
        out.append(P('difficulty changes AI level %s and scale %s' % (ai, sc)) if ok else F('difficulty levels do not differ (AI %s, scale %s)' % (ai, sc)))
        if 'vsf_Scale(' not in s.split('// Mission logic')[-1] and ai[0] == ai[-1]: out.append(F('difficulty scale is never used by mission logic and the AI level is constant'))
    else:
        out.append(F('no difficulty table found (manifest)') if 'PlayerSetDifficulty' not in s else W('difficulty table not in manifest; check by hand'))
    return out

@check('ai_players', ['MIS-AI-01', 'MIS-AI-02'], 'static', kinds=('mission',))
def ai_players(c):
    out = []; comps = [p['id'] for p in c.mi['players'] if p['control'] == 2]
    if not comps:
        # MIS-AI-01 covers computer players that own a town hall; a mission whose every enemy is a scripted player
        # (infiltration: patrols, guards, scripted squads) needs the documented exception MIS-AI-01_OK with a reason
        # (counted and judged by the exceptions check) and an AI_PLAN static/static_waves line for each scripted enemy
        mm = re.search(r'^MIS-AI-01_OK:\s*(.*)$', c.text('Design_Brief.md') or '', re.M); why = mm.group(1) if mm else ''
        scripted = [p for p in c.manifest.get('players', []) if p.get('scripted')]
        plans = ' '.join(_brief_multi(c, 'AI_PLAN')) if c.brief() else ''
        if len(why.strip()) >= 25 and scripted and all(re.search(r'\bP%d\s*::\s*static' % p['id'], plans) for p in scripted):
            return [P('no computer player: every enemy is scripted with a static/static_waves AI_PLAN (MIS-AI-01_OK: %s)' % why.strip()[:60])]
        return [F('no computer player in MapInfo')]
    starts_ai = 'MeleeInitAI' in c.script or 'AIStart' in c.script or 'CampaignInitAI' in c.script
    for p in comps:
        halls = [u for u in c.units if u['player'] == str(p) and u['type'] in TOWNHALLS]
        workers = [u for u in c.units if u['player'] == str(p) and u['type'] in WORKERS]
        if halls and not starts_ai: out.append(F('player %d owns a town hall but no AI is started (MeleeInitAI/AIStart)' % p))
        elif halls and len(workers) < 6: out.append(F('player %d has only %d workers at its bases' % (p, len(workers))))
        elif halls: out.append(P('player %d: town hall, %d workers, AI started after the difficulty choice' % (p, len(workers))))
        else: out.append(W('player %d owns no town hall (scripted enemy); ensure waves come from visible sources' % p))
    free = len(_bases(c)) - len([u for u in c.units if u['type'] in TOWNHALLS])
    b = c.brief() or {}
    if free < 1 and not any('MIS-AI-02_OK' in v for v in b.values()): out.append(F('enemy has no expansion or free base to take'))
    return out

def _ogg_stats(data):
    with tempfile.NamedTemporaryFile(suffix='.ogg', delete=False) as t: t.write(data)
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', t.name, '-f', 's16le', '-ac', '1', '-ar', '16000', '-'], capture_output=True)
    os.unlink(t.name)
    a = np.frombuffer(r.stdout, '<i2').astype(float) / 32768
    if len(a) == 0: return None
    rms = 20 * math.log10(max(1e-9, float(np.sqrt((a ** 2).mean()))))
    frames = a[:len(a) // 400 * 400].reshape(-1, 400); fr = 20 * np.log10(np.maximum(1e-9, np.sqrt((frames ** 2).mean(1))))
    spec = np.abs(np.fft.rfft(a[:16000 * 4])); peak_share = float(np.sort(spec)[-20:].sum() / max(1e-9, spec.sum()))
    return dict(dur=len(a) / 16000, rms=rms, dyn=float(np.percentile(fr, 90) - np.percentile(fr, 10)), tone=peak_share)

@check('voice', ['MIS-VOICE-01', 'MIS-VOICE-02'], 'static', kinds=('mission',))
def voice(c):
    out = []; sd = c.files.get('Base.SC2Data\\GameData\\SoundData.xml')
    calls = re.findall(r'vsf_Say\("([^"]+)",\s*"([^"]+)",\s*StringToText\("([^"]*)"\),\s*StringToText\("([^"]*)"\),\s*([0-9.]+)\)', c.script)
    durs = {sid: float(d) for sid, _, _, _, d in calls}; calls = [(a, b, cc, d) for a, b, cc, d, _ in calls]
    say = re.search(r'void vsf_SayFrom \([^)]*\) \{(.*?)\n\}', c.script, re.S); sb = say.group(1) if say else ''
    if say:
        miss = [k for k, pat in (('talking-head portrait (libNtve_gf_CinematicPortrait)', 'libNtve_gf_CinematicPortrait'), ('fixed duration (c_transmissionDurationSet)', 'c_transmissionDurationSet'),
                                  ('bounded real-time line wait', 'Wait(duration + 0.5, c_timeReal)'), ('line lock so lines never overlap', 'while (vsf_talking')) if pat not in sb]
        out.append(F('vsf_SayFrom lacks: ' + ', '.join(miss)) if miss else P('vsf_SayFrom sends a portrait transmission with fixed duration, waits, and locks against overlap'))
    else: out.append(F('no vsf_SayFrom: lines must go through the queued portrait transmission function'))
    if say and 'PortraitSetVisible(vsf_sayPortrait, PlayerGroupAll(), false' not in sb and 'vsf_HidePortraits()' not in sb:
        out.append(F('vsf_SayFrom never hides its portrait: the video portrait stays at the left edge after the last line; hide it once no line is queued, cinematic lines included'))
    if say and re.search(r'PortraitSetVisible\([^;]*false[^;]*\}[^}]*!vsf_inCinematic|!vsf_inCinematic[^}]*PortraitSetVisible\([^;]*false', sb):
        out.append(F('vsf_SayFrom hides its portrait only outside cinematics: cinematic lines leave the portrait standing for the rest of the run; cleanup must be unconditional once the queue is empty'))
    raw = len(re.findall(r'TransmissionSendForPlayer\(', c.script)) - (1 if 'void vsf_SayFrom' in c.script else 0)
    if raw > 0: out.append(F('%d TransmissionSendForPlayer calls outside vsf_Say (they must wait for the previous line and carry a voice file)' % raw))
    if 'UIDisplayMessage' in c.script.split('// Mission logic')[-1]: out.append(W('mission logic shows text messages; every story line must be a voiced transmission'))
    if not calls: return out + [F('no voiced lines')]
    if sd is None: return out + [F('SoundData.xml missing')]
    sounds = {e.get('id'): e.find('AssetArray').get('File') for e in ET.fromstring(sd).iter('CSound') if e.find('AssetArray') is not None}
    # cinematic mode (libNtve_gf_CinematicMode -> SetAllSoundChannelVolumes Cinematic) sets the Voice, Alert, User11 and
    # User18 channels to 0 and keeps Dialogue at 100; Blizzard's conversation lines use Dialogue. Hollin Reach v1 used
    # Voice, so every line inside the intro cinematic was silent (2026-12-09)
    cats = {e.get('id'): (e.find('Category').get('value') if e.find('Category') is not None else '') for e in ET.fromstring(sd).iter('CSound')}
    muted = sorted(sid for sid, _, _, _ in calls if cats.get(sid, '') != 'Dialogue')
    if muted: out.append(F('%d line sounds are not in the Dialogue category (%s: %s): cinematic mode mutes them, so lines in cinematics are silent' % (len(muted), cats.get(muted[0]) or 'none', ', '.join(muted[:4]))))
    if 'void vsf_SayFrom' in c.script and 'vsf_sayCooldown) { return; }' not in c.script:
        out.append(F('the line runtime has no cooldown for repeated reactive lines (Hollin Reach v1 played "Contact on the station!" twice in a row)'))
    hashes = {}
    for sid, unit, speaker, text in calls:
        f = sounds.get(sid)
        if not f or f not in c.files: out.append(F('line %s ("%s...") has no sound file' % (sid, text[:30]))); continue
        data = c.files[f]; h = hashlib.sha256(data).hexdigest()
        if h in hashes: out.append(F('line %s reuses the audio of %s' % (sid, hashes[h]))); continue
        hashes[h] = sid; st = _ogg_stats(data)
        if st is None: out.append(F('line %s: audio cannot be decoded' % sid)); continue
        need = len(text) / 22.0
        if st['rms'] < -40: out.append(F('line %s is silent (%.0f dB)' % (sid, st['rms'])))
        elif st['tone'] > 0.5 or st['dyn'] < 6: out.append(F('line %s sounds like a tone or noise, not speech' % sid))
        elif st['dur'] < need: out.append(F('line %s lasts %.1f s, too short for %d characters' % (sid, st['dur'], len(text))))
        elif durs.get(sid, 0) + 0.25 < st['dur']: out.append(F('line %s: transmission duration %.2f s is shorter than its audio %.2f s' % (sid, durs.get(sid, 0), st['dur'])))
        else: out.append(P('line %s voiced (%.1f s, %.0f dB)' % (sid, st['dur'], st['rms'])))
    if 'Wait(duration + 0.5, c_timeReal)' not in c.script: out.append(F('lines do not wait for each other (bounded real-time line wait missing)'))
    from sc2forge.shared import voice_audio as VA        # shared across the forges: size and byte-identical reuse
    out += [F(p) for p in VA.problems({sounds[sid]: c.files[sounds[sid]] for sid, *_ in calls if sounds.get(sid) in c.files})]
    return out

@check('briefing', ['MIS-BRIEF-01'], 'static', kinds=('mission',))
def briefing(c):
    m = re.search(r'void vsf_MissionStart \(\) \{(.*?)\n\}', c.script, re.S)
    if not m: return [F('no vsf_MissionStart function (mission opening)')]
    body = m.group(1)
    probs = []
    if 'ObjectiveCreate' not in body: probs.append('no objective created at mission start')
    cin = re.search(r'vsf_PlayCinematic_(\w+)\(\)', body)
    if 'vsf_Say' not in body and not (cin and re.search(r'vsf_SayCine\(', _cine_fns(c.script).get(cin.group(1), ''))): probs.append('no voiced line at mission start (directly or in the intro cinematic)')
    return [F('opening briefing incomplete: ' + ', '.join(probs))] if probs else [P('mission opens with voiced lines and objectives')]

@check('dummy_triggers', ['MIS-TRIG-01'], 'static', kinds=('mission',))
def dummy_triggers(c):
    out = []; s = c.script
    for var, fn in re.findall(r'(\w+)\s*=\s*TriggerCreate\("(\w+)"\)', s):
        body = re.search(r'bool %s \([^)]*\) \{(.*?)\n\}' % fn, s, re.S)
        b = re.sub(r'\s|//[^\n]*|if\s*\(!runActions\)\{returntrue;\}', '', body.group(1)) if body else ''
        if not body: out.append(F('trigger %s calls missing function %s' % (var, fn)))
        elif b in ('', 'returntrue;'): out.append(F('trigger %s (%s) has no actions' % (var, fn)))
        elif not re.search(r'TriggerAddEvent\w*\(%s\b|TriggerExecute\(%s\b' % (var, var), s): out.append(F('trigger %s is never given an event or executed' % var))
    try:
        for t in ET.fromstring(c.files.get('Triggers', b'')).findall('.//Element[@Type="Trigger"]'):
            if t.find('Action') is None: out.append(F('editor trigger %s has no actions' % t.get('Id')))
    except ET.ParseError: pass
    return out or [P('every trigger has actions and an event')]

@check('wave_padding', ['MIS-WAVE-01'], 'static', kinds=('mission',))
def wave_padding(c):
    waves = re.findall(r'vsf_Wave\(([^;]*)\);', c.script.split('// Mission logic')[-1])
    if not waves: return [P('no scripted waves (enemy pressure comes from the AI)')]
    norm = [re.sub(r'\s', '', w) for w in waves]
    dup = {w for w in norm if norm.count(w) > 2}
    comps = {tuple(w.split(',')[1:3]) for w in norm}
    out = []
    if dup: out.append(F('the same wave is repeated more than twice: %s' % list(dup)[:2]))
    if len(waves) >= 3 and len(comps) < 2: out.append(F('all %d waves have the same composition' % len(waves)))
    return out or [P('%d waves with %d different compositions' % (len(waves), len(comps)))]

@check('start_supply', ['MIS-START-01'], 'structural', kinds=('mission',))
def start_supply(c):
    out = []
    for p in [p for p in c.mi['players'] if p['control'] == 1]:
        mine = [u for u in c.units if u['player'] == str(p['id'])]
        cap = sum(TOWNHALLS.get(u['type'], 0) + SUPPLY.get(u['type'], 0) for u in mine)
        try: cust = custom_catalog(c)[0].get('units', {})
        except Exception: cust = {}
        def base_type(t, d=0):     # a custom unit counts like its stock parent (e.g. a hero Queen)
            el = cust.get(t); par = el.get('parent') if el is not None else None
            return base_type(par, d + 1) if par and d < 4 else t
        def food(t):                # a parentless custom unit (campaign hero) states its own Food (K5Kerrigan: none = 0)
            if t in UNIT_SUPPLY: return UNIT_SUPPLY[t]   # stock type (also when overridden, e.g. Probe card button)
            el = cust.get(t)
            if el is not None and not el.get('parent'):
                f = el.find('Food'); return abs(float(f.get('value'))) if f is not None else 0.0
            return UNIT_SUPPLY.get(base_type(t), 0)
        used = sum(food(u['type']) for u in mine)
        # a script that sets the supply at mission start (Blizzard campaign style: SuppliesMade / SuppliesLimit) decides the cap
        sm = re.findall(r'PlayerModifyPropertyInt\(%d, c_playerPropSupplies(Made|Limit), c_playerPropOperSetTo, (\d+)\)' % p['id'], c.script)
        if sm:
            cap = min(int(v) for _, v in sm) if len({k for k, _ in sm}) == 2 else int(sm[0][1])
            # A script supply cap below normal supply logic needs a declared mission-design
            # reason (SUPPLY_CAP: <n> :: <reason> in the brief); silently capping maximum
            # supply reads as a bug in game (playtest feedback).
            brief = c.text('Design_Brief.md') or ''
            if any(k == 'Limit' for k, _ in sm) and not re.search(r'^SUPPLY_CAP:\s*%d\s*::\s*.{25,}' % cap, brief, re.M):
                out.append(F('player %d maximum supply is capped at %d by script without a declared '
                             'SUPPLY_CAP: %d :: <mission-design reason> in Design_Brief.md; normal supply '
                             'logic (town hall + supply buildings) must decide unless the mission declares a cap'
                             % (p['id'], cap, cap)))
        if cap and cap > used + 10: out.append(F('player %d starts with supply %d/%d - too much headroom' % (p['id'], used, cap)))
        elif cap and cap < used: out.append(F('player %d starts supply blocked %d/%d' % (p['id'], used, cap)))
        else: out.append(P('player %d starts at %g/%d supply' % (p['id'], used, cap)))
    return out

@check('empty_areas', ['GEN-NO-LARGE-EMPTY-AREAS'], 'static')
def empty_areas(c):
    """Partial: a quarter-sized window of the playable area without any unit, resource or doodad."""
    L, B, R, T = c.mi['playable']; w, h = (R - L) / 2, (T - B) / 2; pts = [(o['x'], o['y']) for o in c.units + c.doodads]
    empty = []
    for fx in np.linspace(0, 1, 5):
        for fy in np.linspace(0, 1, 5):
            x0, y0 = L + fx * w, B + fy * h
            if not any(x0 <= x <= x0 + w and y0 <= y <= y0 + h for x, y in pts): empty.append('%.0f,%.0f' % (x0 + w / 2, y0 + h / 2))
    if empty: return [F('quarter-sized areas without any content around %s' % ', '.join(empty[:4]))]
    sparse = []
    for fx in np.linspace(0, 1, 5):
        for fy in np.linspace(0, 1, 5):
            x0, y0 = L + fx * w, B + fy * h
            n = sum(1 for x, y in pts if x0 <= x <= x0 + w and y0 <= y <= y0 + h)
            if n < 0.02 * w * h: sparse.append('%.0f,%.0f (%d objects)' % (x0 + w / 2, y0 + h / 2, n))
    return [W('sparse quarter-sized areas: %s - check the preview' % ', '.join(sparse[:3]))] if sparse else [P('no empty quarter-sized area')]

@check('objective_text', ['GEN-NO-SPOILERS-IN-OBJECTIVES', 'MIS-OBJ-01'], 'static', kinds=('mission',))
def objective_text(c):
    """Partial: objective texts must not reveal rewards; completion inside a cinematic is not checked."""
    texts = re.findall(r'ObjectiveCreate\(StringToText\("([^"]*)"\),\s*StringToText\("([^"]*)"\)', c.script)
    bad = [t for pair in texts for t in pair if re.search(r'\breward|\bbonus\b|\d+\s*(minerals|gas|vespene|credits)\b|you will (get|receive)', t, re.I)]
    return [F('objective text reveals a reward: "%s"' % bad[0][:60])] if bad else [P('%d objective texts reveal no reward' % len(texts))]

# ------------------------------------------------------------------ ladder layout
@check('ladder_layout', ['LAD-SIZE-01', 'LAD-SYM-01', 'LAD-BASE-01', 'LAD-DIST-01', 'LAD-FEAT-01'], 'static', kinds=('ladder',))
def ladder_layout(c):
    sys.path.insert(0, os.path.join(ROOT, 'tools', 'sc2')); import measure_maps as mm
    r = mm.measure(c.path); S = MEASURE; out = []
    pc = r['playable_cells']; out.append(P('playable %d cells' % pc) if 16000 <= pc <= 24500 else F('playable area %d cells outside 16000-24500' % pc))
    out.append(P('symmetry %s' % r['symmetry']) if r['symmetry'] != 'none' else F('no rotational or mirror symmetry'))
    nb = r['bases']; out.append(P('%d bases' % nb) if 12 <= nb <= 18 else F('%d bases (measured 12-18)' % nb))
    rd = r['rush_distance']; out.append(F('no ground path between the mains') if rd is None else P('rush distance %.0f' % rd) if 155 <= rd <= 215 else F('rush distance %.0f outside 155-215' % rd))
    for ps in r['per_start']:
        if not 24 <= ps['natural'] <= 42: out.append(F('natural at %.0f cells (measured 24-42)' % ps['natural']))
        if not (ps['main_level'] and ps['natural_level'] and ps['main_level'] > ps['natural_level']): out.append(F('main not above its natural'))
    if not 0 <= r['rocks'] <= 8: out.append(F('%d rocks' % r['rocks']))
    return out

# ------------------------------------------------------------------ brief, self-review, exceptions, provenance, examples
PLACEHOLDER = re.compile(r'^(<.*>|tbd|todo|n/?a|none yet|-|\.\.\.|xxx)$', re.I)
REQ_MISSION = ['MAP_KIND', 'TITLE', 'TILESET', 'PREMISE', 'CHARACTERS', 'ANTAGONIST', 'VOICE_CAST', 'BRIEFING', 'TARGET_DURATION', 'POWER_BUDGET',
               'FIRST_CONTACT', 'WAVES', 'DIFFICULTY_TABLE', 'PREVIOUS_MAPS', 'MAIN_PATTERN', 'SIDE_PATTERN', 'VARIETY',
               'START_SETUP', 'BASES', 'TERRAIN_PLAN']
REQ_LADDER = ['MAP_KIND', 'TITLE', 'TILESET', 'PREVIOUS_MAPS', 'VARIETY', 'BASES', 'TERRAIN_PLAN']

def _num(s):
    m = re.search(r'\d+(\.\d+)?', s or ''); return float(m.group(0)) if m else None

@check('design_brief', ['MIS-PACE-01', 'MIS-PACE-02', 'MIS-DIFF-02', 'MIS-PLOT-01'], 'static', scope='delivery')
def design_brief(c):
    b = c.brief()
    if b is None: return [F('Design_Brief.md missing next to the map (templates/Design_Brief_template.md)')]
    req = REQ_MISSION if c.kind == 'mission' else REQ_LADDER; out = []
    bad = [k for k in req if not b.get(k) or PLACEHOLDER.match(b[k])]
    out.append(F('brief fields missing or placeholder: %s' % ', '.join(bad)) if bad else P('all %d brief fields filled' % len(req)))
    if c.kind == 'mission' and not bad:
        from sc2forge.shared import design_brief as SB      # shared across the forges: duration, power budget, first contact, variety
        shared = SB.problems(c.text('Design_Brief.md'))
        out += [F(p) for p in shared] or [P('shared brief gate: first contact before the earliest objective, budget and variety stated')]
        td = _num(b['TARGET_DURATION'])
        if td is None or not 8 <= td <= 60: out.append(F('TARGET_DURATION %s outside 8-60 minutes' % td))
        if len([x for x in b['CHARACTERS'].split(';') if len(x.split('-')) >= 4]) < 1: out.append(F('CHARACTERS needs name - role - trait - goal - flaw'))
        prev = b['PREVIOUS_MAPS'].lower()
        if not prev.startswith('none'):
            pm = re.search(r'previous main patterns?:\s*([^.;]*)', b['VARIETY'], re.I)
            if not pm: out.append(F('VARIETY must list "previous main patterns: ..." of the previous two maps'))
            elif b['MAIN_PATTERN'].lower().split()[0] in pm.group(1).lower(): out.append(F('MAIN_PATTERN "%s" repeats a previous map' % b['MAIN_PATTERN']))
        if len(set(re.findall(r'\d+', b['DIFFICULTY_TABLE']))) < 3: out.append(F('DIFFICULTY_TABLE must give numbers for the four levels'))
        if c.manifest.get('title') and b['TITLE'].strip() != c.manifest['title']: out.append(F('brief TITLE "%s" is not the map title "%s"' % (b['TITLE'], c.manifest['title'])))
        bt = c.text('Design_Brief.md') or ''
        for kt in re.findall(r'^KEY_TARGETS:\s*(\S+)', bt, re.M):
            m = re.search(r'^PLOT_LOGIC:\s*' + re.escape(kt) + r'\s*::\s*(.+)::\s*(.+)::\s*(.+)$', bt, re.M)
            if not m or min(len(x.strip()) for x in m.groups()) < 15:
                out.append(F('key target %s has no plot-logic chain: add PLOT_LOGIC: %s :: <cause/origin> :: <visible effect shown acting> :: <consequence of removal> - a target that merely blocks a corridor or sits as a prop is not an objective (MIS-PLOT-01)' % (kt, kt)))
    return out

ADMIT = re.compile(r'(to pass the check|to satisfy the check|padding|padded|filler|placeholder|dummy|shortcut|workaround the|work around the check|'
                   r'not really|fake|copied from the example|todo|tbd|lorem)', re.I)

@check('self_review', ['GEN-DEL-03'], 'static', scope='delivery')
def self_review(c):
    t = c.text('Self_Review.md')
    if t is None: return [F('Self_Review.md missing (templates/Self_Review_template.md)')]
    answers = re.findall(r'^\s*A:\s*(.*)$', t, re.M); out = []
    if len(answers) < 14: return [F('self-review answers %d of 14 questions' % len(answers))]
    short = [i + 1 for i, a in enumerate(answers) if len(a.strip()) < 25]
    if short: out.append(F('answers too short or empty: questions %s' % short))
    adm = [(i + 1, ADMIT.search(a).group(0)) for i, a in enumerate(answers) if ADMIT.search(a)]
    if adm: out.append(F('self-review admits shortcuts or padding: %s' % adm))
    if len(set(a.strip().lower() for a in answers)) < len(answers): out.append(F('identical answers repeated'))
    names = {p.get('name', '') for p in c.manifest.get('players', [])} | {l.get('speaker', '') for l in c.manifest.get('lines', [])}
    names |= {u['type'] for u in c.units if u['player'] not in (None, '0')}
    specific = sum(1 for a in answers if any(n and n.lower() in a.lower() for n in names) or re.search(r'\d', a))
    if specific < 6: out.append(F('only %d answers name this map\'s players, speakers, units or numbers (need 6)' % specific))
    return out or [P('self-review complete and specific')]

EXC = re.compile(r'\b([A-Z][A-Z0-9-]+_OK):\s*(.*)')
GENERIC = re.compile(r'^(intended|intentional|by design|needed|required|ok|fine|on purpose|design choice|see above)\W*$', re.I)

@check('exceptions', ['GEN-DEL-04'], 'static', scope='delivery')
def exceptions(c):
    found = []
    for name in ('Design_Brief.md', 'Self_Review.md'):
        t = c.text(name) or ''
        found += [(m.group(1), m.group(2).strip()) for m in EXC.finditer(t)]
    found += [(m.group(1), m.group(2).strip()) for m in EXC.finditer(c.script)]
    # reason-gated relaxations that are not spelled _OK still count against the same cap (no free stacking)
    bt = c.text('Design_Brief.md') or ''
    found += [('NO_BASE', m.group(1).strip()) for m in re.finditer(r'^NO_BASE:\s*(.*)$', bt, re.M)]
    found += [('START_RESOURCES 0/0', m.group(1).strip()) for m in re.finditer(r'^START_RESOURCES:\s*0\s*/\s*0\s*::\s*(.*)$', bt, re.M)]
    out = []
    if len(found) > 3: out.append(F('%d exception lines (max 3)' % len(found)))
    for k, why in found:
        if len(why) < 25 or GENERIC.match(why) or ADMIT.search(why): out.append(F('%s needs a specific, map-related reason (got "%s")' % (k, why[:60])))
    return out or [P('%d exception lines, all with specific reasons' % len(found))]

@check('provenance', ['GEN-DEL-02'], 'static', scope='delivery')
def provenance(c):
    fails = PV.verify(c.path)
    return [F(f) for f in fails] or [P('provenance record complete (%d prompts)' % len(PV.load(c.path)['prompts']))]

@check('not_example', ['GEN-DEL-07'], 'static', scope='delivery')
def not_example(c):
    title = c.manifest.get('title', '')
    if re.search(r'example|structure only|template', title, re.I): return [F('map title marks it as an example: "%s"' % title)]
    mine = {(round(u['x']), round(u['y'])) for u in c.res}
    for ex in glob.glob(os.path.join(ROOT, 'examples', '*', 'build.py')):
        src = open(ex).read()
        import importlib.util
        spec = importlib.util.spec_from_file_location('ex_' + os.path.basename(os.path.dirname(ex)), ex); mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
        proj = mod.make(); theirs = {(round(u['x']), round(u['y'])) for u in proj.units if A.is_mineral(u['type']) or A.is_geyser(u['type'])}
        if mine and len(mine & theirs) > 0.6 * len(mine): return [F('resource layout matches example %s' % os.path.basename(os.path.dirname(ex)))]
        lines = {l['text'] for l in proj.lines}
        if lines & {l.get('text') for l in c.manifest.get('lines', [])}: return [F('voice lines copied from example %s' % os.path.basename(os.path.dirname(ex)))]
    return [P('layout and text differ from all examples')]

# ------------------------------------------------------------------ repository checks
@check('rules_traceability', ['GEN-DEL-08'], 'static', scope='repo')
def rules_traceability(_c=None):
    ids = set()
    for f in glob.glob(os.path.join(ROOT, 'docs', 'rules', '**', '*.md'), recursive=True):
        if os.path.basename(f) == 'README.md': continue
        t = open(f, encoding='utf-8').read()
        ids |= set(re.findall(r'\*\*([A-Z]+(?:-[A-Z]+)*-\d+)\*\*', t)) | set(re.findall(r'^### ([A-Z0-9][A-Z0-9-]+):', t, re.M))
    table = json.load(open(os.path.join(ROOT, 'data', 'rules.json')))['rules']
    out = []
    for i in sorted(ids):
        e = table.get(i)
        if not e: out.append(F('rule %s is documented but not in data/rules.json' % i)); continue
        if e.get('manual'):
            if len(e['manual']) < 20: out.append(F('rule %s is marked manual without a reason' % i))
        else:
            missing = [k for k in e.get('checks', []) if k not in REGISTRY and k not in ('deliver_gate', 'selftest')]
            if not e.get('checks') or missing: out.append(F('rule %s has no existing check (%s)' % (i, missing or 'none')))
    for k in table:
        if k not in ids: out.append(F('data/rules.json lists %s which no rule document defines' % k))
    covered = {k for e in table.values() for k in e.get('checks', [])}
    for name, r in REGISTRY.items():
        if name not in covered: out.append(F('check %s is not linked to any rule in data/rules.json' % name))
        for rid in r['rules']:
            if rid not in table or name not in table[rid].get('checks', []): out.append(F('check %s claims rule %s but data/rules.json does not map it' % (name, rid)))
    return out or [P('%d rules traced: every rule has a check or a manual reason' % len(ids))]

OUTPUT_SOURCE_ALLOWED = ('output/dustfall_relay_v2/build_dustfall_relay_v2.py', 'output/dustfall_relay_v2/Design_Brief.md',
                         'output/rimegate/build_rimegate.py', 'output/rimegate/Design_Brief.md')

@check('repo_clean', ['GEN-DEL-06'], 'structural', scope='repo')
def repo_clean(_c=None):
    try: files = subprocess.run(['git', 'ls-files', '-co', '--exclude-standard'], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split('\n')
    except Exception as e: return [F('git not available: %s' % e)]
    out = []
    for f in filter(None, files):
        p = os.path.join(ROOT, f)
        if not os.path.isfile(p): continue
        low = f.lower()
        if low.endswith(('.sc2map', '.sc2mod', '.sc2campaign', '.s2ma', '.mpq', '.sc2replay')) or 'secret' in low: out.append(F('forbidden file in repository: %s' % f)); continue
        head = open(p, 'rb').read(4)
        if head in (b'MPQ\x1a', b'MPQ\x1b', b'HMAP', b'H2CS', b'MASK'): out.append(F('binary SC2 data in repository: %s' % f))
        # owner-approved exception: the Dustfall Relay v2 source (build script and brief) only
        if f.startswith(('external/', 'output/')) and not f.endswith('README.md') and f not in OUTPUT_SOURCE_ALLOWED: out.append(F('git-ignored folder content tracked: %s' % f))
        if os.path.getsize(p) > 2_000_000: out.append(F('large file %s (%.1f MB) - only measured numbers and own renders belong here' % (f, os.path.getsize(p) / 1e6)))
    return out or [P('no third-party maps, mods or extracted data in the repository')]

# ------------------------------------------------------------------ v2: bounds, terrain encoding, data, bases
FOOT = {'mineral': (1.0, 0.5), 'geyser': (1.5, 1.5), 'hall': (2.5, 2.5)}

@check('objects_in_playable', ['GEN-BOUNDS-01'], 'structural')
def objects_in_playable(c):
    """Every unit, resource, start location and building lies with its footprint inside the playable bounds as SC2
    reads them (MapInfo playable rect = object coordinates, no flip/offset; verified on 34 Blizzard maps), and the
    playable area covers the designed map (enough walkable ground inside)."""
    L, B, R, T = c.mi['playable']; W, H = c.mi['width'], c.mi['height']; out = []
    if not (0 <= L < R <= W and 0 <= B < T <= H): return [F('playable bounds %s do not fit the %dx%d map' % ([L, B, R, T], W, H))]
    bad = []
    for o in c.objs:
        if o['tag'] == 'ObjectDoodad': continue
        if o['tag'] == 'ObjectPoint' and o['type'] != 'StartLoc': continue
        t = o['type']; hx, hy = FOOT['mineral'] if A.is_mineral(t) else FOOT['geyser'] if A.is_geyser(t) else FOOT['hall'] if t in TOWNHALLS or t == 'StartLoc' else (0.5, 0.5)
        if not (L <= o['x'] - hx and o['x'] + hx <= R and B <= o['y'] - hy and o['y'] + hy <= T): bad.append('%s at %.1f,%.1f' % (t, o['x'], o['y']))
    out.append(F('%d objects outside the playable bounds %s: %s' % (len(bad), [L, B, R, T], '; '.join(bad[:6]))) if bad else P('all units, resources and start locations inside the playable bounds %s' % [L, B, R, T]))
    lv, _ = c.map.heightmap(); cl = A.cell_levels(lv)
    inside = cl[B:T, L:R]; walk_in = float((inside >= 1).mean())
    walk_all = int((cl >= 1).sum()); walk_out = walk_all - int((inside >= 1).sum())
    mp = c.manifest.get('playable')
    if walk_in < 0.4: out.append(F('only %.0f %% of the playable area is walkable ground' % (100 * walk_in)))
    elif mp and list(mp) != [L, B, R, T]: out.append(F('MapInfo playable bounds %s differ from the designed bounds %s' % ([L, B, R, T], mp)))
    else: out.append(P('playable area covers the designed ground (%.0f %% walkable inside)' % (100 * walk_in)))
    return out

PAINTED_LAYERS = {'Pnp', 'Pnb', 'Cda', 'Pcl', 'Pde', 'Vsh'}   # the layer names found on the 34 measured Blizzard maps

@check('painted_layers', ['GEN-BOUNDS-02'], 'structural')
def painted_layers(c):
    W, H = c.mi['width'], c.mi['height']; out = []
    for n, b in c.files.items():
        if not n.startswith('CellAttribute_'): continue
        k = n.split('_', 1)[1]; hdr = int.from_bytes(b[:4], 'little')
        if k not in PAINTED_LAYERS: out.append(F('%s: unknown painted layer (not used by Blizzard maps)' % n))
        if hdr != W * H * 8 or len(b) != W * H + 4: out.append(F('%s: header %d / size %d, expected %d / %d for %dx%d (paints the wrong cells)' % (n, hdr, len(b), W * H * 8, W * H + 4, W, H)))
    return out or [P('no painted cell layer with a wrong size or unknown name')]

def _cc_cells(c):
    s = c.files.get('t3Terrain.xml', b'').decode('utf-8', 'replace')
    return {int(i): int(f) for i, f in re.findall(r'<cc i="(\d+)" f="(\d+)"', s)}, s

@check('cliff_vertex_rule', ['GEN-TER-06'], 'structural')
def cliff_vertex_rule(c):
    """Inside every non-ramp 2x2 cliff cell the edge midpoints carry the higher corner level and the centre the
    second-highest corner level (measured on Blizzard ladder maps); other shapes render as black holes."""
    lv, _ = c.map.heightmap(); lv = np.asarray(lv, int); Hh, Wh = lv.shape; cw = (Wh - 1) // 2
    cc, _ = _cc_cells(c); n = bad = 0; where = []
    for j in range(0, Hh - 2, 2):
        for i in range(0, Wh - 2, 2):
            b = lv[j:j + 3, i:i + 3]
            if b.min() == b.max() or cc.get((j // 2) * cw + i // 2) == 2: continue
            n += 1; cs = sorted([b[0, 0], b[0, 2], b[2, 0], b[2, 2]], reverse=True)
            okc = b[1, 1] == cs[1] and b[0, 1] == max(b[0, 0], b[0, 2]) and b[2, 1] == max(b[2, 0], b[2, 2]) and b[1, 0] == max(b[0, 0], b[2, 0]) and b[1, 2] == max(b[0, 2], b[2, 2])
            if not okc:
                bad += 1
                if len(where) < 4: where.append('%d,%d' % (i, j))
    if n == 0: return [P('no cliff cells')]
    share = bad / n    # Blizzard ladder maps: 3-10 % variant cells (notches, ramp shoulders); the inverted rule gives ~100 %
    return [F('%d of %d cliff cells (%.0f %%) do not follow the measured cliff vertex rule, e.g. at %s (black holes in editor and game)' % (bad, n, 100 * share, ', '.join(where)))] if share > 0.3 else \
           [P('%d cliff cells follow the cliff vertex rule' % n)]

@check('cliff_cell_shapes', ['GEN-TER-10'], 'structural')
def cliff_cell_shapes(c):
    """No cliff cell with a shape Blizzard maps never use: a walkable vertex whose height offset reaches the next level
    (ramp carved over single vertices) or a lone spike/notch vertex. These render as black squares along cliffs and
    ramp sides. Forge maps must have none; foreign maps only warn (Blizzard maps: 0-4 notch cells, never a height
    above level)."""
    from sc2forge.terrain import cliff_cell_defects
    lv, f1 = c.map.cliff_offsets(); bad = cliff_cell_defects(lv, f1)
    if not bad: return [P('no cliff cell with a height above its level or a spike/notch vertex')]
    kinds = {}
    for _, _, k in bad: kinds[k] = kinds.get(k, 0) + 1
    msg = '%d cliff cells with shapes Blizzard maps never use (%s), e.g. at %s (black squares beside ramps and cliffs)' % (
        len(bad), ', '.join('%d %s' % (v, k) for k, v in sorted(kinds.items())), ', '.join('%d,%d' % (i, j) for i, j, _ in bad[:6]))
    return [F(msg)] if c.manifest.get('tool') else [W(msg)]

def _ramp_entries(c):
    out = []
    num = r'([-\d.e+]+)'
    for r in c.map.ramps():
        g = lambda k: re.search(k + r'="u\(' + num + ', ' + num + r'\) r\(' + num + ', ' + num + r'\) c=\(' + num + ', ' + num + r'\) w=' + num + ' h=' + num + '"', r)
        d = int(re.search(r'dir="(\d+)"', r).group(1)); hi = int(re.search(r' hi="(\d+)"', r).group(1)); lo = int(re.search(r' lo="(\d+)"', r).group(1))
        pc = {k: [float(v) for v in g(k).groups()] for k in ('mid', 'base', 'leftLo', 'rightLo')}
        out.append(dict(d=d, hi=hi, lo=lo, **pc))
    return out

@check('ramp_template', ['GEN-TER-13'], 'structural')
def ramp_template(c):
    """Every diagonal ramp matches the measured Blizzard ramp (729 ramps on 33 ladder maps, all of them PASS):
    width w = n * sqrt(2) (n = 1..6), centre on odd/odd vertices for odd n and even/even for even n, side pieces
    leftLo/rightLo at mid -/+ w * r and base at mid + 2 * uphill, and the vertex template around the slope
    (sc2forge.terrain.ramp_template: slope heights in eighths of the level step, low side gutters, high top edge,
    low foot). Any other slope vertex or side shape renders as black patches at the ramp (Rimegate LE)."""
    from sc2forge.terrain import ramp_template as RT, DIRS
    lv, f1 = c.map.cliff_offsets(); lv = np.asarray(lv, int); Hh, Wh = lv.shape
    bad = []; raised = np.zeros(lv.shape, bool); n_ok = 0; ents = _ramp_entries(c)
    for e in ents:
        if e['d'] not in DIRS: continue      # axis-aligned ramps (dir 0..3): 9 of 738 Blizzard ramps, not generated
        sx, sy = DIRS[e['d']]; cx, cy, w = e['mid'][4], e['mid'][5], e['mid'][6]; n = int(round(w / math.sqrt(2)))
        tag = 'ramp at %g,%g dir %d' % (cx, cy, e['d']); why = []
        if not 1 <= n <= 6 or abs(w - n * math.sqrt(2)) > 0.01: why.append('width %.3f is not n x 1.414' % w)
        if cx != int(cx) or cy != int(cy) or int(cx) % 2 != n % 2 or int(cy) % 2 != n % 2: why.append('centre parity (needs %s vertices for width %d x 1.414)' % ('odd/odd' if n % 2 else 'even/even', n))
        exp = {'leftLo': (cx - n * sy, cy + n * sx), 'rightLo': (cx + n * sy, cy - n * sx), 'base': (cx + 2 * sx, cy + 2 * sy)}
        for k, (ex, ey) in exp.items():
            if abs(e[k][4] - ex) > 1e-3 or abs(e[k][5] - ey) > 1e-3: why.append('%s piece at %.2f,%.2f instead of %g,%g' % (k, e[k][4], e[k][5], ex, ey))
        lo_off, hi_off = (e['lo'] - 1) * 2.0, (e['hi'] - 1) * 2.0; miss = []
        if not why:
            for u, v, kind, k in RT(n):
                if abs(u) >= 6: continue      # outer rim: 1 of 729 Blizzard ramps (Automaton) differs there
                x = int(cx) + (u + v) // 2 * sx; y = int(cy) + (u - v) // 2 * sy
                if not (0 <= x < Wh and 0 <= y < Hh): continue
                if kind == 'high': good = lv[y, x] == e['hi'] and abs(f1[y, x] - hi_off) < 0.05
                else:
                    want = lo_off + (hi_off - lo_off) * k / 8.0; good = lv[y, x] == e['lo'] and abs(f1[y, x] - want) < 0.05
                    if kind == 'raised': raised[y, x] = True
                if not good: miss.append('%s u=%d v=%d at %d,%d' % (kind, u, v, x, y))
            if miss: why.append('%d template vertices differ (%s)' % (len(miss), '; '.join(miss[:3])))
        if why: bad.append(tag + ': ' + ', '.join(why))
        else: n_ok += 1
    base = np.where(lv == 0, -8.0, (lv - 1) * 2.0); slope = (lv >= 1) & (np.abs(f1 - base) > 0.05)
    for e in ents:      # axis-aligned ramps are not templated: their surroundings are not stray slope
        if e['d'] not in DIRS:
            x0, y0 = int(e['mid'][4]), int(e['mid'][5]); raised[max(0, y0 - 8):y0 + 9, max(0, x0 - 8):x0 + 9] = True
    stray = slope & ~raised
    out = []
    if bad: out.append(F('%d of %d ramps differ from the measured Blizzard ramp: %s' % (len(bad), len(ents), ' | '.join(bad[:3]))))
    if stray.any():
        j, i = np.argwhere(stray)[0]
        msg = '%d slope vertices (raised above their level) outside every ramp template, e.g. at %d,%d' % (int(stray.sum()), i, j)
        # Blizzard maps also have hand-sculpted slopes and axis-aligned ramps (2-76 such vertices on 25 of 33 maps): only
        # forge maps, whose generator writes slopes only through Terrain.ramp, must have none
        out.append(F(msg) if c.manifest.get('tool') else W(msg))
    return out or [P('%d diagonal ramps match the measured Blizzard ramp template (width, centre parity, side pieces, vertices)' % n_ok)]

@check('cliff_cell_flags', ['GEN-TER-14'], 'structural')
def cliff_cell_flags(c):
    """All four cells of every non-ramp cliff cell carry bit 1 in t3CellFlags, as on Blizzard maps (98.7-100 %% of
    cliff cells on 33 ladder maps). Ramp cells are not checked (their flag pattern is not understood yet)."""
    import struct
    d = c.files.get('t3CellFlags')
    if not d: return [F('t3CellFlags missing')]
    W, H = struct.unpack_from('<II', d, 24); fl = np.frombuffer(d[32:32 + W * H], np.uint8).reshape(H, W)
    lv, _ = c.map.heightmap(); lv = np.asarray(lv, int); cc, _ = _cc_cells(c); cw = W // 2; n = full = 0; where = []
    for cy in range(H // 2):
        for cx in range(cw):
            if cc.get(cy * cw + cx) == 2: continue
            b = lv[cy * 2:cy * 2 + 3, cx * 2:cx * 2 + 3]
            if b.min() == b.max(): continue
            n += 1
            if (fl[cy * 2:cy * 2 + 2, cx * 2:cx * 2 + 2] & 1).all(): full += 1
            elif len(where) < 4: where.append('%d,%d' % (cx * 2, cy * 2))
    if n == 0: return [P('no cliff cells')]
    share = full / n
    if share < 0.97: return [F('only %d of %d cliff cells (%.0f %%) flag all four cells in t3CellFlags (Blizzard 98.7-100 %%), e.g. at %s' % (full, n, 100 * share, ', '.join(where)))]
    return [P('%d of %d cliff cells flag all four cells in t3CellFlags' % (full, n))]

@check('ramp_cell_flags', ['GEN-TER-15'], 'structural')
def ramp_cell_flags(c):
    """Inside ramp cliff cells (cliffCellList f=2) bit 0 of t3CellFlags is set exactly on the three outer 2x2 cliff
    cells around each ramp side piece (leftLo/rightLo) and nowhere else, as on Blizzard ladder maps (98.5-100 %% of
    ramp cells on 33 maps). Bit 0 on the cells along the slope's top edge draws a black diagonal staircase on every
    ramp in editor and game (Kessel's Rest). Forge maps must match exactly; foreign maps need 97 %%."""
    import struct
    from sc2forge.terrain import side_piece_cells
    d = c.files.get('t3CellFlags')
    if not d: return [F('t3CellFlags missing')]
    Wc, Hc = struct.unpack_from('<II', d, 24); fl = np.frombuffer(d[32:32 + Wc * Hc], np.uint8).reshape(Hc, Wc)
    cc, _ = _cc_cells(c); cw = Wc // 2; rc = np.zeros((Hc, Wc), bool)
    for i, f in cc.items():
        if f == 2: cy, cx = divmod(i, cw); rc[cy * 2:cy * 2 + 2, cx * 2:cx * 2 + 2] = True
    if not rc.any(): return [P('no ramp cells')]
    frames = [(e['mid'][4], e['mid'][5], e['d'], int(round(e['mid'][6] / math.sqrt(2)))) for e in _ramp_entries(c) if e['d'] in (4, 5, 6, 7)]
    pred = side_piece_cells(Wc, Hc, frames); act = (fl & 1).astype(bool)
    bad = rc & (pred != act); n = int(rc.sum()); share = 1 - bad.sum() / n
    if not bad.any(): return [P('%d ramp cells carry the Blizzard t3CellFlags pattern' % n)]
    j, i = np.argwhere(bad)[0]
    msg = '%d of %d ramp cells (%.1f %%) differ from the Blizzard t3CellFlags pattern (%d flagged on the slope, %d side-piece cells unflagged), e.g. cell %d,%d: black staircases on the ramps' % (
        int(bad.sum()), n, 100 * (1 - share), int((bad & act).sum()), int((bad & ~act).sum()), i, j)
    if c.manifest.get('tool') or share < 0.97: return [F(msg)]
    return [W(msg)]

@check('doodad_types', ['GEN-DOOD-01'], 'static')
def doodad_types(c):
    """No blocked doodad (engine error at mission start, e.g. SmokeStack_* actors with zero model bounds) and, as a
    warning, no doodad type that no Blizzard ladder or campaign map places (names measured locally, data/blizzard_doodads.json), and as a
    warning, doodad types whose model lies under Assets\\Effects (data/doodad_effect_models.json). Warn only: 5 such types are
    placed by Blizzard maps themselves (e.g. ProtossEnergyLine, WaterDropsDoodad)."""
    from sc2forge.mission import blocked_doodad, blizzard_doodads
    known = blizzard_doodads(); out = []
    bad = sorted({d['type'] for d in c.doodads if blocked_doodad(d['type'])})
    if bad: out.append(F('%d blocked doodad types placed: %s (%s)' % (len(bad), ', '.join(bad), blocked_doodad(bad[0]))))
    eff = json.load(open(os.path.join(HERE, '..', 'lib', 'sc2forge', 'data', 'doodad_effect_models.json')))
    fx = sorted({d['type'] for d in c.doodads if d['type'] in eff['effects_model_types'] and not blocked_doodad(d['type'])})
    if fx: out.append(W('%d doodad types whose model lies under Assets\\Effects (particle-only effect models; SmokeStack_* raised "Model produces empty (zero) bounds"): %s' % (len(fx), ', '.join(fx[:8]))))
    odd = sorted({d['type'] for d in c.doodads if d['type'] not in known and not blocked_doodad(d['type']) and d['type'] not in fx})
    if odd: out.append(W('%d doodad types no Blizzard ladder or campaign map places (unproven look and engine behaviour): %s' % (len(odd), ', '.join(odd[:8]))))
    return out or [P('%d doodad types, all placed on Blizzard maps' % len({d['type'] for d in c.doodads}))]

@check('ui_layout_refs', ['GEN-UI-01'], 'structural')
def ui_layout_refs(c):
    """The map ships no SC2Layout file and hooks no Blizzard UI frame by path (DialogControlHookup): such references
    break with game patches and raise "UI: Failed to locate specified Desc". The PremiumIcon message seen in Kessel's
    Rest comes from Blizzard's own lobby (Glue) layouts, not from the map (docs/format/components.md)."""
    lay = [n for n in c.files if n.lower().endswith('.sc2layout')]
    hook = re.findall(r'DialogControlHookup[A-Za-z]*\s*\([^;]*"([^"]+)"', c.script)
    # PremiumIcon exists only in Blizzard lobby layouts; a shipped file naming
    # it (layout, hookup or Desc reference) is the map's own doing and FAILs.
    # With no such file the in-game line is unproven client noise, never
    # claimed fixed (docs/format/components.md A/B test).
    out = []
    if lay: out.append(F('map ships UI layout files: %s' % ', '.join(lay[:4])))
    if hook: out.append(F('script hooks Blizzard UI frames by path: %s' % ', '.join(hook[:4])))
    prem = [n for n, d in c.files.items() if b'PremiumIcon' in (d if isinstance(d, bytes) else str(d).encode('utf-8', 'replace'))]
    if prem: out.append(F('shipped files name the Blizzard lobby frame PremiumIcon: %s; remove the layout/hookup/Desc reference (GEN-UI-01)' % ', '.join(prem[:4])))
    return out or [P('no SC2Layout files and no UI frame hookups (dialogs are created by the script only)')]

@check('counter_placement', ['MIS-COUNTER-02'], 'static', kinds=('mission',))
def counter_placement(c):
    """Script dialogs (counters, panels) do not sit in the top-left corner, where the objectives panel and the timer
    windows are (Kessel's Rest: the counter at 20,250 top-left overlapped the objectives)."""
    bad = []
    for w, h, a, x, y in re.findall(r'DialogCreate\((\d+),\s*(\d+),\s*(c_anchor\w+),\s*(\d+),\s*([^,]+),', c.script):
        if a == 'c_anchorTopLeft' and int(x) < 450:
            yy = re.match(r'\d+', y.strip()); yy = int(yy.group(0)) if yy else 0
            if yy < 700: bad.append('%sx%s at %s,%s top-left' % (w, h, x, y.strip()))
    return [F('dialog in the objectives corner: %s' % '; '.join(bad[:3]))] if bad else [P('no script dialog in the objectives corner')]

@check('walkthrough_rocks', ['GEN-DOOD-03'], 'static')
def walkthrough_rocks(c):
    """Solid-looking doodads (rocks, cliff pieces, formations) without an actor footprint must not cover walkable ground
    that is not painted unpathable (CellAttribute_Pnp): units walk through them although they look impassable (Kessel's
    Rest: Rock_Cliff_Chunks, MarSaraCliffDoodadLarge). Forge maps paint no pathing, so any such doodad fails; Blizzard
    maps paint pathing under most of theirs and only warn above 50 %% (33 ladder maps: 0-47 %%)."""
    import struct, math as M
    from sc2forge.mission import walkthrough_solid, solid_disc
    lv, _ = c.map.heightmap(); cl = A.cell_levels(np.asarray(lv, int)); Hc, Wc = cl.shape
    b = c.files.get('CellAttribute_Pnp'); Pn = np.frombuffer(b[4:4 + Wc * Hc], np.uint8).reshape(Hc, Wc) if b and len(b) >= 4 + Wc * Hc else np.zeros((Hc, Wc), np.uint8)
    n = 0; bad = []
    for d in c.doodads:
        if not walkthrough_solid(d['type']): continue
        # the whole visual disc by size class (Hollin Reach v1: only 1 cell around the centre was tested, so a giant ice
        # formation passed while most of it stood on open, walkable floor)
        n += 1; sc = float((d['el'].get('Scale') or '1').split(',')[0])
        k = sum(1 for i, j in solid_disc(d['type'], d['x'], d['y'], sc, (Hc, Wc)) if cl[j, i] >= 1 and Pn[j, i] == 0)
        if k >= 2: bad.append(d)
    if not bad: return [P('%d solid doodads without footprint, none on walkable ground' % n)]
    kinds = collections.Counter(d['type'] for d in bad)
    msg = '%d of %d solid-looking doodads without footprint stand on walkable, unpainted ground (units walk through them): %s' % (
        len(bad), n, ', '.join('%s x%d' % kv for kv in kinds.most_common(4)))
    if c.manifest.get('tool'): return [F(msg)]
    return [W(msg)] if len(bad) > 0.5 * n else [P(msg + ' (foreign map, within the Blizzard range)')]

@check('doodad_variety', ['GEN-DOOD-02'], 'static', kinds=('mission',))
def doodad_variety(c):
    """Doodad variety and grouping as on Blizzard campaign maps (52 maps of SC2GameData measured locally): distinct types
    p10 28 / median 51; per-type spread (Clark-Evans ratio of nearest same-type neighbours, median over types with 15+
    pieces) median 0.45, p90 0.63 (lower = grouped compositions, 1 = random scatter). A map with fewer than 28 types AND a
    spread above 0.63 looks like the same few doodads sprinkled everywhere (Kessel's Rest: 26 types, 0.67). Forge maps
    fail, foreign maps warn (2 of 52 Blizzard campaign maps, indoor/space ones, fall in that zone)."""
    from scipy.spatial import cKDTree
    ds = c.doodads
    if len(ds) < 50: return [P('fewer than 50 doodads, variety not measured')]
    cnt = collections.Counter(d['type'] for d in ds); xy = np.array([(d['x'], d['y']) for d in ds])
    area = max(1.0, np.ptp(xy[:, 0]) * np.ptp(xy[:, 1])); Rs = []
    for t, k in cnt.items():
        if k < 15: continue
        p = np.array([(d['x'], d['y']) for d in ds if d['type'] == t]); dd, _ = cKDTree(p).query(p, 2)
        Rs.append(float(dd[:, 1].mean() / (0.5 / math.sqrt(k / area))))
    rmed = float(np.median(Rs)) if Rs else 0.0; nt = len(cnt); top, tk = cnt.most_common(1)[0]
    msg = '%d doodad types (Blizzard campaign p10 28, median 51), spread %.2f (median 0.45, p90 0.63), top type %s %.0f %%' % (nt, rmed, top, 100.0 * tk / len(ds))
    if nt < 28 and rmed > 0.63: return [F(msg) if c.manifest.get('tool') else W(msg)]
    if nt < 28 or rmed > 0.63: return [W(msg)]
    return [P(msg)]

@check('ramp_widths', ['GEN-TER-11'], 'static')
def ramp_widths(c):
    """Every rampList entry is a walkable ramp; on ladder maps each main ramp (the ramp nearest a start location)
    measures 4 cells like every Blizzard main ramp (3.5-4.5; rampList w 1.414 with the library carve), and every ramp
    has a symmetric partner of exactly the same width and cell count. Width = 2 x the largest clearance inside the slope
    cluster; it depends on w and on the rim shape (w 4.24 gives 6.32 on a straight diagonal rim, 8.0 on a circle)."""
    from sc2forge import pathing as PT
    lv, h = c.map.heightmap(); walk = PT.walk_grid(lv, h, c.res, c.mi['playable'])
    cl = PT.ramp_clusters(walk, h); rl = PT.ramp_list(c.map.terrain_xml()); out = []; forge = bool(c.manifest.get('tool'))
    for r in rl:
        if not any(math.hypot(k['x'] - r['x'], k['y'] - r['y']) <= 6.0 for k in cl):
            msg = 'ramp at %.0f,%.0f (w %.2f) is not walkable (no slope cluster within 6 cells)' % (r['x'], r['y'], r['w'])
            out.append(F(msg) if forge else W(msg))
    if c.kind == 'ladder' and cl:
        mf, sym = PT.symmetry_of(c, [(k['x'], k['y']) for k in cl])
        for s0 in [u for u in c.units if u['type'] == 'StartLocation']:
            k = min(cl, key=lambda k: math.hypot(k['x'] - s0['x'], k['y'] - s0['y']))
            msg = 'main ramp of the start at %.0f,%.0f measures %.2f wide (%d cells), Blizzard main ramps measure 4.0' % (s0['x'], s0['y'], k['width'], k['cells'])
            if not 3.5 <= k['width'] <= 4.5: out.append(F(msg) if forge else W(msg))
        for k in cl:
            mx, my = mf(k['x'], k['y'])
            mate = [q for q in cl if math.hypot(q['x'] - mx, q['y'] - my) <= 1.5]
            if not any(q['width'] == k['width'] and q['cells'] == k['cells'] for q in mate):
                msg = 'ramp at %.0f,%.0f (%.2f wide, %d cells) has no equal symmetric partner (%s)' % (k['x'], k['y'], k['width'], k['cells'],
                      ', '.join('%.2f/%d' % (q['width'], q['cells']) for q in mate) or 'none')
                out.append(F(msg) if forge else W(msg))
    return out or [P('%d ramps walkable%s' % (len(rl), ', main ramps 4 wide, every ramp symmetric' if c.kind == 'ladder' else ''))]

@check('unreachable_ground', ['GEN-TER-12'], 'static')
def unreachable_ground(c):
    """No unit, start location or resource stands on walkable ground that ground units cannot reach (mineral walls
    count as open, the gap behind a mineral line is ignored), and on ladder maps every unreachable pocket of 3+ cells
    has a symmetric partner of the same size (decorative mesas as on Blizzard maps are fine; one-sided pockets are a
    shaping error). Blizzard maps hide their mesas with painted pathing, so foreign maps only warn."""
    from sc2forge import pathing as PT
    from scipy import ndimage as ndi
    lv, h = c.map.heightmap(); walk = PT.walk_grid(lv, h, c.res, c.mi['playable'], pnp=c.pnp()); forge = bool(c.manifest.get('tool'))
    isl = PT.islands(walk, c.res); out = []      # painted no-pathing (Pnp) is a wall, not an unreachable pocket
    lab, _ = ndi.label(walk, structure=np.ones((3, 3))); sz = np.bincount(lab.ravel()); sz[0] = 0; big = int(sz.argmax())
    stuck = []
    for u in c.units + [r for r in c.res if not PT.is_wall_mineral(r['type'])]:
        i, j = int(u['x']), int(u['y'])
        if 0 <= j < lab.shape[0] and 0 <= i < lab.shape[1] and lab[j, i] not in (0, big): stuck.append('%s at %.0f,%.0f' % (u['type'], u['x'], u['y']))
    if stuck: out.append((F if forge else W)('%d objects on unreachable ground: %s' % (len(stuck), ', '.join(stuck[:6]))))
    if c.kind == 'ladder':
        mf, sym = PT.symmetry_of(c, [(x, y) for _, x, y in isl]); one = []
        for n, x, y in [i for i in isl if i[0] >= 3]:
            mx, my = mf(x, y)
            if not any(m == n and math.hypot(mx - a, my - b) <= 2 for m, a, b in isl): one.append('%d cells at %.0f,%.0f' % (n, x, y))
        if one: out.append((F if forge else W)('%d one-sided unreachable pockets: %s' % (len(one), '; '.join(one[:6]))))
    if isl: out.append(P('%d unreachable pockets (%s), none holds an object%s' % (len(isl), ', '.join('%d' % i[0] for i in isl[:8]),
                         ', all symmetric' if c.kind == 'ladder' else '')) if not out else W('%d unreachable pockets in total' % len(isl)))
    return out or [P('all walkable ground is reachable (mineral walls counted as open)')]

@check('terrain_tables', ['GEN-TER-07'], 'structural')
def terrain_tables(c):
    W, H = c.mi['width'], c.mi['height']; out = []; _, s = _cc_cells(c)
    m = re.search(r'blockTextureSetList num="(\d+)"', s); nb = int(m.group(1)) if m else -1
    out.append(F('blockTextureSetList has %d entries, needs %d (one per 8x8 block)' % (nb, (W // 8) * (H // 8))) if nb != (W // 8) * (H // 8) else P('block texture list matches the map size'))
    m = re.search(r'cliffCellList num="(\d+)"', s); ncc = int(m.group(1)) if m else -1
    out.append(F('cliffCellList num %d, needs %d' % (ncc, (W // 2) * (H // 2))) if ncc != (W // 2) * (H // 2) else P('cliff cell list matches the map size'))
    b = c.files.get('t3TextureMasks', b'')
    if len(b) > 64:
        mw, mh = int.from_bytes(b[12:16], 'little'), int.from_bytes(b[16:20], 'little'); d = np.frombuffer(b[64:], np.uint8)
        tiles = (mw // 64) * (mh // 64); tile = 2048
        if len(d) != 8 * tiles * tile: out.append(F('t3TextureMasks size does not match its header'))
        else:
            lay = d.reshape(8, tiles * tile)[:, ::97]; sums = (lay >> 4).astype(int).sum(0)
            off = float((sums != 15).mean())
            out.append(F('texture blend weights do not sum to 15 in %.0f %% of sampled pixels (Blizzard maps: always 15)' % (100 * off)) if off > 0.02 else P('texture blend weights sum to 15'))
    return out

BLIZZ_IDS = os.path.join(ROOT, 'tools', 'lib', 'sc2forge', 'data', 'blizzard_terrain_ids.json')

@check('terrain_ids_verified', ['GEN-TER-09'], 'structural')
def terrain_ids_verified(c):
    """Texture set, textures, cliff sets and lighting must all appear on a Blizzard map scanned on the box
    (tools/scan_terrain_ids.py -> blizzard_terrain_ids.json). A guessed name renders black or missing terrain."""
    B = json.load(open(BLIZZ_IDS)); sets, tex, cl, li = set(), set(), set(), set()
    for v in B.values(): sets |= set(v['texture_sets']); tex |= set(v['textures']); cl |= set(v['cliffs']); li.add(v['lighting'])
    s = c.files.get('t3Terrain.xml', b'').decode('utf-8', 'replace')
    used_sets = [n for n in re.findall(r'<textureSet i="\d+" name="([^"]+)"', s)]
    used_tex = [n for n in re.findall(r'<texture i="\d+" name="([^"]+)"', s)]
    used_cl = re.findall(r'<cliffSet i="\d+" name="([^"]+)"', s)
    bad = ['texture set ' + n for n in used_sets if n not in sets] + ['texture ' + n for n in used_tex if n not in tex] + \
          ['cliff set ' + n for n in used_cl if n not in cl]
    if c.mi.get('lighting') not in li: bad.append('lighting %s' % c.mi.get('lighting'))
    if not used_sets or not used_tex or not used_cl: bad.append('t3Terrain.xml lists no texture set, textures or cliff sets')
    if bad: return [F('terrain names not found on any of %d Blizzard maps (guessed names render black or missing): %s' % (len(B), ', '.join(bad)[:300]))]
    return [P('texture set %s, %d textures, %d cliff sets and lighting %s all appear on Blizzard maps' % (', '.join(used_sets), len(used_tex), len(used_cl), c.mi.get('lighting')))]

BLIZZ_DEP_ORDER = ['Liberty (Mod)', 'Liberty (Campaign)', 'Swarm', 'Void (Mod)', 'Void Multi']   # Liberty (Campaign) right after its mod, as in traynor01

@check('dependencies', ['EDITOR-09'], 'structural')
def dependencies(c):
    s = c.files.get('DocumentInfo', b'').decode('utf-8', 'replace')
    deps = re.findall(r'<Value>(bnet:[^<]+)</Value>', s)
    idx = [next((k for k, n in enumerate(BLIZZ_DEP_ORDER) if n in d), -1) for d in deps]
    if not deps: return [F('DocumentInfo lists no dependencies')]
    if -1 in idx: return [F('unknown dependency: %s' % deps[idx.index(-1)])]
    if idx != sorted(idx): return [F('dependencies out of Blizzard order (base mod first, newest last): %s' % ', '.join(d.split('/')[0][5:] for d in deps))]
    hd = c.files.get('DocumentHeader', b''); pos = [hd.find(d.encode()) for d in deps]
    if -1 in pos or pos != sorted(pos): return [F('DocumentHeader dependencies differ from DocumentInfo or are out of order')]
    return [P('dependencies in Blizzard order: %s' % ', '.join(d.split('/')[0][5:] for d in deps))]

@check('start_resources', ['MIS-START-02'], 'static', kinds=('mission',))
def start_resources(c):
    m = re.search(r'PlayerModifyPropertyInt\(\w+, c_playerPropMinerals, c_playerPropOperSetTo, (\d+)\)', c.script)
    if not m: return [F('mission never sets the starting minerals (players start with 0)')]
    g = re.search(r'PlayerModifyPropertyInt\(\w+, c_playerPropVespene, c_playerPropOperSetTo, (\d+)\)', c.script)
    if not g: return [F('mission never sets the starting gas (c_playerPropVespene SetTo missing; declare and set both minerals and gas, MIS-START-02)')]
    minerals, gas = int(m.group(1)), int(g.group(1))
    # MIS-START-02: the melee default is 50/0. Any other script values must be declared
    # in the brief as START_RESOURCES: <minerals>/<gas> :: <reason> and match the script
    # exactly, minerals AND gas; an undeclared change (or a declaration the script does
    # not honour) is a design decision nobody recorded.
    d = (c.brief() or {}).get('START_RESOURCES', '')
    declared = None
    if d:
        parts = [x.strip() for x in d.split('::')]
        dm = re.match(r'^(\d+)\s*/\s*(\d+)$', parts[0]) if parts else None
        if not dm or len(parts) != 2 or not parts[1]:
            return [F('START_RESOURCES declaration "%s" is not START_RESOURCES: <minerals>/<gas> :: <reason> (MIS-START-02)' % d[:60])]
        declared = (int(dm.group(1)), int(dm.group(2)))
        if declared != (minerals, gas):
            return [F('starting resources %d/%d in the script do not match the brief declaration START_RESOURCES: %d/%d; make the script set the declared minerals and gas, or correct the declaration (MIS-START-02)'
                      % (minerals, gas, declared[0], declared[1]))]
    if minerals <= 0:
        # 0/0 stays the narrow exception: START_RESOURCES: 0/0 :: <reason of 8+ words>, on a
        # NO_BASE mission only (nothing can be bought without production)
        parts = [x.strip() for x in d.split('::')]
        nb = _no_base_mode(c)
        if declared == (0, 0) and len(parts) == 2 and len(re.findall(r'[A-Za-z]{2,}', parts[1])) >= 8 and nb is not None and not nb[0]:
            return [P('starting resources 0/0 declared in the brief for a no-base mission: %s' % parts[1][:60])]
        return [F('starting minerals set to 0 (only a NO_BASE mission may declare START_RESOURCES: 0/0 :: <reason of 8+ words>, MIS-START-02)')]
    if declared is None and (minerals, gas) != (50, 0):
        return [F('undeclared starting resources %d/%d: the melee default is 50/0, so declare any other values in the brief as START_RESOURCES: %d/%d :: <reason> (MIS-START-02)'
                  % (minerals, gas, minerals, gas))]
    init = re.search(r'void vsf_MissionInit \(\) \{(.*?)\n\}', c.script, re.S)
    if not init or 'vsf_InitPlayers' not in init.group(1): return [F('starting resources are not set at map initialization')]
    return [P('starting resources set at initialization (%d minerals, %d gas%s)' % (minerals, gas, ', declared in the brief' if declared else ', melee default'))]

def _hall_spots(c):
    """Hall spots: from the build manifest, else inferred from resource clusters (hall >= 6 cells from minerals)."""
    if c.manifest.get('bases'): return [dict(hall=tuple(b['hall']), minerals=[tuple(p) for p in b['minerals']], geysers=[tuple(p) for p in b['geysers']]) for b in c.manifest['bases']]
    out = []
    for cl, spot in _bases(c):
        if spot is None: continue
        out.append(dict(hall=tuple(spot), minerals=[(u['x'], u['y']) for u in cl if A.is_mineral(u['type'])], geysers=[(u['x'], u['y']) for u in cl if A.is_geyser(u['type'])]))
    return out
    res = [(u['x'], u['y'], A.is_geyser(u['type'])) for u in c.res]; groups = []
    for r in res:
        for g in groups:
            if any(math.hypot(r[0] - q[0], r[1] - q[1]) < 8 for q in g): g.append(r); break
        else: groups.append([r])
    out = []
    for g in groups:
        if sum(1 for r in g if not r[2]) < 4: continue
        mx, my = np.mean([r[0] for r in g]), np.mean([r[1] for r in g]); best = None
        for x in np.arange(math.floor(mx) - 12 + 0.5, mx + 12, 1.0):
            for y in np.arange(math.floor(my) - 12 + 0.5, my + 12, 1.0):
                dmin = min(math.hypot(x - r[0], y - r[1]) - (1.0 if r[2] else 0) for r in g)
                if dmin < 6.0: continue
                sc = sum(math.hypot(x - r[0], y - r[1]) for r in g)
                if best is None or sc < best[0]: best = (sc, x, y)
        if best: out.append(dict(hall=(best[1], best[2]), minerals=[(r[0], r[1]) for r in g if not r[2]], geysers=[(r[0], r[1]) for r in g if r[2]]))
    return out

FLAT_WORDS = ('Decal', 'Splat', 'Logo', 'Tarmac', 'Trim', 'Crack')   # ground decals without a footprint (Blizzard ladder maps put these on hall spots)

def _cell_flags(c):
    f = c.files.get('t3CellFlags', b''); W, H = struct.unpack_from('<II', f, 24)
    return np.frombuffer(f[32:32 + W * H], np.uint8).reshape(H, W)

def _footprint_buildable(c, lvv, cx, cy, w, level):
    """w x w footprint centred on (cx, cy): every vertex on `level` (>= 1) and no cell flagged as cliff/ramp."""
    x0, y0 = int(round(cx - w / 2.0)), int(round(cy - w / 2.0)); fl = _cell_flags(c)
    if x0 < 0 or y0 < 0 or y0 + w > fl.shape[0] or x0 + w > fl.shape[1]: return False
    v = lvv[y0:y0 + w + 1, x0:x0 + w + 1]
    return bool(v.min() == v.max() == level and level >= 1 and not (fl[y0:y0 + w, x0:x0 + w] & 1).any())

@check('base_spots_clear', ['GEN-RES-04', 'GEN-RES-06'], 'static')
def base_spots_clear(c):
    """Every town-hall spot (5x5 + 2-cell margin), its mineral line, the area between hall and resources and the
    geysers are free of doodads and unbuildable cells; the footprint lies on one level inside the playable bounds."""
    from sc2forge.mission import base_reserved_mask, doodad_size, FOOTPRINT
    Wd, Hd = c.mi['width'], c.mi['height']; L, B, R, T = c.mi['playable']
    ours = bool(c.manifest.get('tool'))   # built by sc2forge: our doodad footprints are known
    lv, _ = c.map.heightmap(); cl = A.cell_levels(lv); bases = _hall_spots(c); out = []
    if not bases: return [W('no bases found')]
    lvv = np.asarray(lv, int)
    for b in bases:
        hx, hy = b['hall']; name = 'base %.1f,%.1f' % (hx, hy); probs = []
        x0, y0 = int(hx - 2.5), int(hy - 2.5)
        if not (L <= hx - 2.5 and hx + 2.5 <= R and B <= hy - 2.5 and hy + 2.5 <= T): probs.append('hall footprint outside the playable bounds')
        else:
            verts = lvv[max(0, y0):y0 + 6, max(0, x0):x0 + 6]
            if verts.size and verts.min() != verts.max() or verts.min() < 1: probs.append('hall footprint not on one walkable level (levels %s)' % sorted(set(verts.ravel().tolist())))
        mask = base_reserved_mask(Wd, Hd, [b], core=True)
        hits = []
        for d in c.doodads:
            if any(w in d['type'] for w in FLAT_WORDS): continue
            sc = float((d['el'].get('Scale') or '1').split(',')[0]); rad = FOOTPRINT[doodad_size(d['type'])] * sc
            r = rad + 0.5; xs = slice(max(0, int(d['x'] - r - 1)), min(Wd, int(d['x'] + r) + 2)); ys = slice(max(0, int(d['y'] - r - 1)), min(Hd, int(d['y'] + r) + 2))
            yy, xx = np.mgrid[ys, xs]; near = np.hypot(xx + 0.5 - d['x'], yy + 0.5 - d['y']) <= r
            if (mask[ys, xs] & near).any(): hits.append('%s at %.1f,%.1f' % (d['type'], d['x'], d['y']))
        if hits: probs.append('%d doodads on the hall spot / mineral line / geysers: %s' % (len(hits), '; '.join(hits[:3])))
        lvl = int(cl[int(hy), int(hx)])
        uneven = [(x, y) for (x, y) in b['minerals'] + b['geysers'] if int(cl[min(Hd - 1, int(y)), min(Wd - 1, int(x))]) != lvl]
        if uneven: probs.append('%d resources not on the hall level' % len(uneven))
        # GEN-RES-06: the whole footprint must be buildable, not just its centre cell: a geyser beside a cliff edge gave
        # a partly red 3x3 grid for "Mutate into Extractor" (The Molt, Kessel's Rest). Buildable = all vertices of the
        # footprint on the hall's level and no cell with the cliff/ramp flag (t3CellFlags bit 0, which covers all four
        # cells of every 2x2 cliff cell, so a cliff corner within 2 cells of the footprint edge already blocks it).
        red = [('geyser', x, y) for (x, y) in b['geysers'] if not _footprint_buildable(c, lvv, x, y, 3, lvl)]
        if not _footprint_buildable(c, lvv, hx, hy, 5, lvl): red.append(('town hall', hx, hy))
        if red: probs.append('%d footprints partly unbuildable (red placement grid): %s' % (len(red), ', '.join('%s at %.1f,%.1f' % r for r in red[:4])))
        # Without our build manifest the hall spot is inferred and doodad footprints are unknown (Blizzard ladder maps put
        # lights, fog, plates and grass there), so foreign maps only get a warning.
        out.append((F if ours else W)('%s: %s' % (name, '; '.join(probs))) if probs else P('%s: hall spot, mineral line and geysers clear and buildable' % name))
    return out

# Effect radii are not measured (no game data on the box); conservative values (larger than the community-documented ones).
ZONE_RADIUS = {'InhibitorZoneSmall': 4.5, 'InhibitorZoneMedium': 6.0, 'InhibitorZoneLarge': 7.5,
               'AccelerationZoneSmall': 4.5, 'AccelerationZoneMedium': 6.0, 'AccelerationZoneLarge': 7.5}
BLOCKER_RADIUS = {'PathingandSightBlocker2x2Doodad': 1.5, 'PathingandSightBlocker1x1Doodad': 1.0}

@check('special_objects_clear', ['GEN-RES-05'], 'static')
def special_objects_clear(c):
    """Inhibitor/acceleration zones and pathing-and-sight blockers: centre on walkable ground, the whole effect radius
    inside the playable bounds and off every hall spot, mineral line and geyser (the core area of GEN-RES-04)."""
    from sc2forge.mission import base_reserved_mask
    Wd, Hd = c.mi['width'], c.mi['height']; L, B, R, T = c.mi['playable']
    objs = [(o, ZONE_RADIUS[o['type']]) for o in c.units if o['type'] in ZONE_RADIUS] + \
           [(o, BLOCKER_RADIUS[o['type']]) for o in c.doodads if o['type'] in BLOCKER_RADIUS]
    if not objs: return [P('no zones or sight blockers placed')]
    lv, _ = c.map.heightmap(); cl = A.cell_levels(np.asarray(lv, int))
    core = base_reserved_mask(Wd, Hd, _hall_spots(c), core=True); yy, xx = np.mgrid[0:Hd, 0:Wd]; bad = []
    for o, r in objs:
        x, y = o['x'], o['y']; why = []
        if not (L <= x - r and x + r <= R and B <= y - r and y + r <= T): why.append('radius leaves the playable bounds')
        elif cl[int(y), int(x)] < 1: why.append('centre not on walkable ground')
        if (core & (np.hypot(xx + 0.5 - x, yy + 0.5 - y) <= r)).any(): why.append('radius %.1f touches a hall spot / mineral line / geyser' % r)
        if why: bad.append('%s at %.1f,%.1f: %s' % (o['type'], x, y, ', '.join(why)))
    if bad: return [F('; '.join(bad[:4]))]
    return [P('%d zones / sight blockers on walkable ground, inside the bounds and clear of every base' % len(objs))]

@check('doodad_mix', ['GEN-TER-08'], 'static', kinds=('mission',))
def doodad_mix(c):
    from sc2forge.mission import doodad_size
    if not c.doodads: return [W('no doodads')]
    big = [d for d in c.doodads if doodad_size(d['type']) == 'large']; share = len(big) / len(c.doodads)
    sc = [float((d['el'].get('Scale') or '1').split(',')[0]) for d in c.doodads if d['type'].startswith('Rock') or 'Rock' in d['type'] and doodad_size(d['type']) == 'large']; out = []
    out.append(F('%.0f %% of doodads are large (Blizzard Mar Sara campaign map about 6 %%, limit 15 %%)' % (100 * share)) if share > 0.15 else P('%.0f %% large doodads' % (100 * share)))
    out.append(F('rocks scaled up to %.2f (Blizzard campaign rocks at most 1.5)' % max(sc)) if sc and max(sc) > 1.5 else P('rock scales within 1.5'))
    return out

_IDS = None
def _ids():
    global _IDS
    if _IDS is None: _IDS = json.load(open(os.path.join(ROOT, 'tools', 'lib', 'sc2forge', 'data', 'sc2_ids.json')))
    return _IDS

@check('object_ids', ['GEN-IDS-01'], 'structural')
def object_ids(c):
    """Every placed unit type and doodad type exists in the catalogs of the map's dependency mods (data/sc2_ids.json,
    scanned from Core/Liberty/Swarm/Void/VoidMulti): a guessed id shows up as a missing model or a dropped object."""
    ids = _ids(); u, d = set(ids['units']), set(ids['doodads'])
    u |= set(custom_catalog(c)[0]['units'])   # custom units defined in the map's own GameData (custom_content checks them)
    deps = c.files.get('DocumentInfo', b'').decode('utf-8', 'replace')
    for dep, extra in (ids.get('extra_dependencies') or {}).items():
        if dep in deps: u |= set(extra.get('units', []))   # e.g. Hercules: only with the Liberty campaign dependency
    bad = sorted({o['type'] for o in c.units if o['type'] not in u} | {o['type'] for o in c.doodads if o['type'] not in d})
    if bad: return [F('%d object types not in the dependency catalogs: %s' % (len(bad), ', '.join(bad[:6])))]
    return [P('%d unit and %d doodad types, all in the dependency catalogs' % (len({o['type'] for o in c.units}), len({o['type'] for o in c.doodads})))]

@check('tech_ids', ['MIS-TECH-01'], 'static', kinds=('mission',))
def tech_ids(c):
    """Tech restrictions and start upgrades name real catalog ids, and the script carries exactly the manifest's list."""
    ids = _ids(); out = []
    calls = re.findall(r'TechTree(Unit|Upgrade)(Allow|AddLevel)\((\d+), "([^"]+)"', c.script)
    bad = ['%s %s' % (k, i) for k, _, _, i in calls if i not in set(ids['units' if k == 'Unit' else 'upgrades'])]
    if bad: out.append(F('unknown tech ids: %s' % ', '.join(bad[:6])))
    want = set()
    for p, t in (c.manifest.get('tech') or {}).items():
        want |= {('Unit', 'Allow', p, u) for u in t['deny_units']} | {('Upgrade', 'Allow', p, u) for u in t['deny_upgrades']} | {('Upgrade', 'AddLevel', p, u) for u in t['add_levels']}
    have = set(calls)
    if want - have: out.append(F('tech rules in the manifest missing from the script: %s' % sorted(want - have)[:4]))
    return out or [P('%d tech calls, all ids known, script matches the declared tech list' % len(calls)) if calls else P('no tech restrictions declared')]

@check('teams', ['MIS-TEAM-01'], 'static', kinds=('mission',))
def teams(c):
    """Every pair of map players has an explicit alliance at map init (vsf_Team, allied iff same team); scripted
    enemies (MapProject.scripted) are 'neutral' control in MapInfo so MeleeInitAI never starts an AI for them and the
    computer players' melee AI start is unaffected; computer players that own a town hall keep 'computer' control."""
    out = []; mi = {p['id']: p for p in c.mi['players'] if p['id'] not in (0, 15)}
    man = {p['id']: p for p in c.manifest.get('players', [])}
    pairs = {(int(a), int(b)): v == 'true' for a, b, v in re.findall(r'vsf_Team\((\d+), (\d+), (true|false)\);', c.script)}
    init = re.search(r'void vsf_MissionInit \(\) \{(.*?)\n\}', c.script, re.S)
    if len(man) > 1 and (not init or 'vsf_SetupTeams' not in init.group(1)): out.append(F('alliances are not set at map init (vsf_SetupTeams)'))
    miss = [(a, b) for a in man for b in man if a != b and (a, b) not in pairs]
    if miss: out.append(F('%d player pairs without an alliance setting, e.g. %s' % (len(miss), miss[:3])))
    wrong = [(a, b) for (a, b), v in pairs.items() if a in man and b in man and v != (man[a]['team'] == man[b]['team'])]
    if wrong: out.append(F('alliance differs from the team table for %s' % wrong[:3]))
    for pid, p in man.items():
        ctl = mi.get(pid, {}).get('control')
        if p.get('scripted') and ctl == 2: out.append(F('scripted player %d is a computer slot: MeleeInitAI would start an AI for it' % pid))
        if p['control'] == 'computer' and ctl != 2: out.append(F('AI player %d is not a computer slot in MapInfo' % pid))
    if 'AIStart(' in c.script.split('// Mission logic')[-1]: out.append(F('mission logic starts an AI by hand (AIStart): only MeleeInitAI runs the computer players'))
    return out or [P('%d players, every pair allied/hostile as their teams; %d scripted players without AI' % (len(man), sum(1 for p in man.values() if p.get('scripted'))))]

@check('voice_delivery', ['MIS-VOICE-03'], 'static', kinds=('mission',))
def voice_delivery(c):
    """Every voiced line carries a delivery note and a portrait unit type that exists; the subtitle shows the clean words
    (no *stress* or (0.3) markup) and the dialogue script ships in the map."""
    lines = c.manifest.get('lines') or []; out = []; units = set(_ids()['units'])
    if not lines: return [W('no voiced lines in the manifest')]
    nod = [l['id'] for l in lines if len((l.get('delivery') or '').strip()) < 4]
    if nod: out.append(F('%d lines without a delivery note: %s' % (len(nod), ', '.join(nod[:5]))))
    badp = [l['id'] for l in lines if l['unit'] not in units]
    if badp: out.append(F('portrait unit types unknown: %s' % ', '.join(badp[:5])))
    subs = re.findall(r'vsf_Say\("[^"]+",\s*"[^"]+",\s*StringToText\("[^"]*"\),\s*StringToText\("([^"]*)"\)', c.script)
    mk = [t[:40] for t in subs if re.search(r'\*|\(\d+(\.\d+)?\)|\[emotion', t)]
    if mk: out.append(F('subtitles show delivery markup: %s' % mk[:2]))
    if not reader.has_forge_file(c.files, 'Dialogue_Script.md'): out.append(F('dialogue script (StarSkillForge/Dialogue_Script.md) missing'))
    return out or [P('%d lines with delivery notes and portraits; subtitles clean; dialogue script included' % len(lines))]

from sc2forge.mission import BUILD_FOOT   # structure footprints (cells), shared with MapProject.decorate

@check('building_placement', ['GEN-PLACE-01'], 'static')
def building_placement(c):
    """Every placed building of a player stands on legal ground: its whole footprint inside the playable bounds, on one
    walkable cliff level, not on a ramp slope, not overlapping another building, a resource or a solid doodad."""
    from sc2forge.mission import doodad_size, FOOTPRINT
    from sc2forge.lanes import is_flat_doodad
    L, B, R, T = c.mi['playable']; lv, hg = c.map.heightmap(); lv = np.asarray(lv, int); cl = A.cell_levels(lv); walk = A.walkable(lv, hg)
    hs = np.stack([hg[:-1, :-1], hg[1:, :-1], hg[:-1, 1:], hg[1:, 1:]]); slope = (hs.max(0) - hs.min(0)) > 0.5
    occ = np.zeros(cl.shape, int)
    for r in c.res:
        fw, fh = (3, 3) if A.is_geyser(r['type']) else (2, 1); x0, y0 = int(round(r['x'] - fw / 2)), int(round(r['y'] - fh / 2))
        occ[max(0, y0):y0 + fh, max(0, x0):x0 + fw] = -1
    bad = []; n = 0
    try: cust = custom_catalog(c)[0].get('units', {})       # custom structures use their parent's footprint
    except Exception: cust = {}
    def foot(t, d=0):
        if t in BUILD_FOOT or d > 4: return BUILD_FOOT.get(t)
        el = cust.get(t); par = el.get('parent') if el is not None else None
        return foot(par, d + 1) if par else None
    gas_on = {(round(r['x'] * 2), round(r['y'] * 2)) for r in c.res if A.is_geyser(r['type'])}
    for u in c.units:
        k = foot(u['type'])
        if not k or u['player'] in (None, '0'): continue
        if u['type'] in ('Extractor', 'Refinery', 'Assimilator'):     # gas buildings sit on a geyser by design
            n += 1
            if (round(u['x'] * 2), round(u['y'] * 2)) not in gas_on: bad.append('%s (P%s) at %.1f,%.1f: not on a geyser' % (u['type'], u['player'], u['x'], u['y']))
            continue
        n += 1; x0, y0 = int(round(u['x'] - k / 2)), int(round(u['y'] - k / 2)); ys, xs = slice(y0, y0 + k), slice(x0, x0 + k); why = []
        if not (L <= x0 and x0 + k <= R and B <= y0 and y0 + k <= T): why.append('outside the playable bounds')
        else:
            if not walk[ys, xs].all() or len(set(cl[ys, xs].ravel().tolist())) != 1: why.append('not on one walkable level')
            elif slope[ys, xs].any(): why.append('on a slope')
            if (occ[ys, xs] == -1).any(): why.append('on a resource')
            elif (occ[ys, xs] > 0).any(): why.append('overlaps another building')
            occ[ys, xs] = np.where(occ[ys, xs] == 0, 1, occ[ys, xs])
        for d in c.doodads:
            if is_flat_doodad(d['type']) or any(w in d['type'] for w in FLAT_WORDS): continue
            sc = float((d['el'].get('Scale') or '1').split(',')[0]); rad = FOOTPRINT[doodad_size(d['type'])] * sc * 0.5
            if x0 - rad < d['x'] < x0 + k + rad and y0 - rad < d['y'] < y0 + k + rad: why.append('on doodad %s' % d['type']); break
        if why: bad.append('%s (P%s) at %.1f,%.1f: %s' % (u['type'], u['player'], u['x'], u['y'], ', '.join(why)))
    if bad: return [F('%d buildings on illegal ground: %s' % (len(bad), '; '.join(bad[:4])))]
    return [P('%d buildings on legal ground (one level, no slope, no overlap with buildings, resources or doodads)' % n)]

def _user_starts(c):
    users = {p['id'] for p in c.mi['players'] if p['control'] == 1}
    man = {p['id']: p for p in c.manifest.get('players', [])}
    return [tuple(man[i]['start']) for i in users if i in man and man[i].get('start')] or \
           [(o['x'], o['y']) for o in c.objs if o['tag'] == 'ObjectPoint' and o['type'] == 'StartLoc'][:1]

@check('mission_mains', ['MIS-MAIN-01'], 'static', kinds=('mission',))
def mission_mains(c):
    """The player's main stays sparse and readable (owner rule after Rimegate LE, applied to missions): at most
    lanes.MAIN_SOLID_MAX solid doodads deeper than 3 cells inside the main and at most MIS_MAIN_DENSITY non-flat doodads
    per 100 cells of the main plateau."""
    lanes, lv, hg, starts, walk = _lane_input(c); out = []
    for s in _user_starts(c):
        mm = lanes.main_mask(lv, hg, s); area = int(mm.sum())
        if area == 0: out.append(W('no main plateau at %.0f,%.0f' % s)); continue
        dd = [(d['type'], d['x'], d['y']) for d in c.doodads]; sol = lanes.main_solid_doodads(mm, dd)
        inside = [t for t, x, y in dd if 0 <= int(y) < mm.shape[0] and 0 <= int(x) < mm.shape[1] and mm[int(y), int(x)] and not lanes.is_flat_doodad(t)]
        dens = 100.0 * len(inside) / area
        if len(sol) > lanes.MAIN_SOLID_MAX: out.append(F('player main at %.0f,%.0f: %d solid doodads deeper than %.0f cells (limit %d): %s' % (s[0], s[1], len(sol), lanes.MAIN_DEPTH, lanes.MAIN_SOLID_MAX, ', '.join(sorted({t for t, *_ in sol})[:4]))))
        if dens > lanes.MIS_MAIN_DENSITY: out.append(F('player main at %.0f,%.0f: %.1f non-flat doodads per 100 cells (limit %.0f)' % (s[0], s[1], dens, lanes.MIS_MAIN_DENSITY)))
        if not out: out.append(P('player main at %.0f,%.0f: %d cells, %d solid doodads in the build space, %.1f doodads per 100 cells' % (s[0], s[1], area, len(sol), dens)))
    return out or [W('no player start found')]

@check('enemy_base_space', ['MIS-BASE-01'], 'static', kinds=('mission',))
def enemy_base_space(c):
    """Every computer town hall keeps room to build (Kessel's Rest: enemy bases too cramped): at least
    lanes.BASE_SPACE_MIN free cells within lanes.BASE_SPACE_R of the hall on its level, after buildings, resources,
    mineral-line gaps and non-flat doodads (Blizzard pool mains: min 96, p10 146, median 216)."""
    from sc2forge.mission import BUILD_FOOT
    lanes, lv, hg, starts, walk = _lane_input(c)
    comp = {p['id'] for p in c.mi['players'] if p['control'] == 2}
    halls = [u for u in c.units if u['type'] in ('Hatchery', 'Lair', 'Hive', 'CommandCenter', 'OrbitalCommand', 'PlanetaryFortress', 'Nexus')
             and u['player'] is not None and int(u['player']) in comp]
    if not halls: return [P('no computer town halls')]
    foot = lambda t: BUILD_FOOT.get(t, 2 if A.is_mineral(t) else 3 if A.is_geyser(t) else 0)
    out = []; ok = []
    for h in halls:
        reg, free = lanes.base_build_space(lv, hg, walk, h['x'], h['y'], c.units, c.res, c.doodads, foot)
        if free < lanes.BASE_SPACE_MIN: out.append((F if c.manifest.get('tool') else W)('player %s %s at %.0f,%.0f: only %d free build cells within %.0f (need %d)' % (h['player'], h['type'], h['x'], h['y'], free, lanes.BASE_SPACE_R, lanes.BASE_SPACE_MIN)))
        else: ok.append('%.0f,%.0f %d' % (h['x'], h['y'], free))
    return out or [P('%d computer halls with room to build: %s' % (len(halls), '; '.join(ok)))]

def _functions(script):
    """name -> (start offset, body) of every top-level Galaxy function."""
    out = {}
    for m in re.finditer(r'^(?:bool|void|int|fixed|unit|point|text|string) (\w+) \([^)]*\) \{\n(.*?)^\}', script, re.S | re.M):
        out[m.group(1)] = (m.start(), m.group(2))
    return out

@check('drop_loads', ['MIS-DROP-01'], 'static', kinds=('mission',))
def drop_loads(c):
    """Drops carry what their ships can hold (Kessel's Rest: 12 Marines, 6 Marauders and 2 Siege Tanks out of one
    Medivac): vsf_Drop splits the cargo over several ships of at most their capacity (Medivac, Overlord, Warp Prism 8
    slots; Hercules 30, which needs the Liberty campaign dependency), at most 8 ships per call even on Brutal."""
    cg = json.load(open(os.path.join(ROOT, 'tools', 'lib', 'sc2forge', 'data', 'cargo.json')))
    fn = _functions(c.script); out = []
    if 'vsf_Drop' in fn and 'vsf_ShipCap' not in fn['vsf_Drop'][1]:
        out.append(F('vsf_Drop spawns the whole cargo under one dropship (old runtime without per-ship capacity)'))
    sc = re.search(r'pct\[4\] = (\d+);', c.script); brutal = int(sc.group(1)) if sc else 150
    deps = c.files.get('DocumentInfo', b'').decode('utf-8', 'replace'); calls = 0
    for m in re.finditer(r'vsf_Drop\(\s*\d+,\s*"(\w+)",[^;]*?,\s*"(\w+)",\s*(\d+),\s*"(\w+)",\s*(\d+),\s*"(\w+)",\s*(\d+),\s*"(\w+)",\s*(\d+)\)', c.script):
        calls += 1; ship = m.group(1); cap = cg['capacity'].get(ship)
        if cap is None: out.append(F('vsf_Drop with %s, which is no known transport' % ship)); continue
        if ship == 'Hercules' and 'Liberty.SC2Campaign' not in deps: out.append(F('Hercules drop without the Liberty campaign dependency (MapProject.hercules())'))
        slots = sum(((int(m.group(k + 1)) * brutal + 50) // 100) * cg['cargo'].get(m.group(k), 2) for k in (2, 4, 6, 8))
        for k in (2, 4, 6, 8):
            if int(m.group(k + 1)) > 0 and m.group(k) not in cg['cargo']:
                out.append(F('%s has no known cargo size (data/cargo.json): the split over ships cannot be checked' % m.group(k)))
            if int(m.group(k + 1)) > 0 and cg['cargo'].get(m.group(k), 2) > cg.get('max_unit_size', {}).get(ship, 99):
                out.append(F('%s does not fit into a %s (cargo size %d, the ship takes units up to %d)' % (m.group(k), ship, cg['cargo'].get(m.group(k), 2), cg['max_unit_size'][ship])))
        ships = -(-slots // cap)
        if ships > 8: out.append(F('drop of %d cargo slots on Brutal needs %d %s (limit 8): use a Hercules or split the wave' % (slots, ships, ship)))
    return out or [P('%d drop calls, every one fits its ships (capacity per ship, at most 8 ships on Brutal)' % calls)]

@check('side_quests', ['MIS-SIDE-01', 'MIS-REWARD-01'], 'static', kinds=('mission',))
def side_quests(c):
    """Side quests are presented clearly (Kessel's Rest): the announcing line plays before the marker and the
    timer; ping, label and vision come from the target unit (vsf_QuestMark), and the timer's expiry pings nothing
    elsewhere; declared targets (MapProject.side_quest) have a ground path from the player start and every entry point,
    and no non-guard enemy structure inside the hold radius. Rewards are never silent: TechTreeUpgradeAddLevel only in
    vsf_TechInit and vsf_RewardUpgrade (Kessel's Rest granted armour and melee level 1 without a word)."""
    fn = _functions(c.script); out = []; n = 0
    users = {p['id'] for p in c.mi['players'] if p['control'] == 1}
    start = ('vsf_TechInit', 'vsf_MissionInit', 'vsf_MissionStart', 'vsf_FinishPick')     # difficulty levels of computers at start
    for name, (_, body) in fn.items():
        if name == 'vsf_RewardUpgrade': continue
        for m in re.finditer(r'TechTreeUpgradeAddLevel\(\s*(\w+)', body):
            pid = int(m.group(1)) if m.group(1).isdigit() else None
            if name == 'vsf_TechInit' or (name in start and pid is not None and pid not in users): continue
            out.append(F('%s grants an upgrade silently (TechTreeUpgradeAddLevel, player %s); give units or resources, or use vsf_RewardUpgrade after announcing it' % (name, m.group(1)))); break
    for name, (_, body) in fn.items():
        for m in re.finditer(r'ObjectiveCreate\([^;]*,\s*false\)', body):
            n += 1; qm = max(body.find('vsf_QuestMark('), body.find('vsf_QuestMarkPoint(')); say = body.find('vsf_Say('); cd = body.find('vsf_CountdownStart(')
            for e in re.findall(r'vsf_CountdownStart\([^;]*"(\w+)"\)', body):
                if e in fn and 'vsf_Ping(' in fn[e][1]: out.append(F('%s (expiry of a side quest) pings another place; show the consequence with vision and dialogue' % e))
            if qm < 0: out.append(F('%s: side objective without vsf_QuestMark (ping, label and vision from the target unit)' % name)); continue
            if say < 0 or say > qm or (cd >= 0 and say > cd): out.append(F('%s: the marker or the timer comes before the announcing line' % name))
    qs = c.manifest.get('quests') or []
    if qs:
        from scipy.ndimage import label as _label
        lanes, lv, hg, starts, walk = _lane_input(c); lab, _ = _label(walk); Hc, Wc = walk.shape
        def comp(x, y):
            best = None
            for dj in range(-5, 6):
                for di in range(-5, 6):
                    j, i = int(y) + dj, int(x) + di
                    if 0 <= j < Hc and 0 <= i < Wc and lab[j, i] and (best is None or abs(dj) + abs(di) < best[0]): best = (abs(dj) + abs(di), lab[j, i])
            return best[1] if best else 0
        from sc2forge.mission import BUILD_FOOT
        comp_ids = {p['id'] for p in c.mi['players'] if p['control'] in (2, 3)}
        for q in qs:
            tx, ty = q['target']; tc = comp(tx, ty)
            for nm, (x, y) in [('player start', s) for s in _user_starts(c)] + [('entry %.0f,%.0f' % tuple(e), e) for e in q['entries']]:
                if not tc or comp(x, y) != tc: out.append(F('side quest %s: no ground path from the %s to the target' % (q['name'], nm)))
            if q.get('hold_radius'):
                foes = [u for u in c.units if u['player'] is not None and int(u['player']) in comp_ids and int(u['player']) not in q['guards']
                        and u['type'] in BUILD_FOOT and math.hypot(u['x'] - tx, u['y'] - ty) <= q['hold_radius']]
                if foes: out.append(F('side quest %s: %d enemy base structures inside the %.0f-cell hold radius (%s): the quest becomes a base assault' % (
                    q['name'], len(foes), q['hold_radius'], ', '.join(sorted({'%s (player %s)' % (u['type'], u['player']) for u in foes})))))
    return out or [P('%d side objectives marked from their targets after the announcement, %d declared quests reachable, no silent upgrades' % (n, len(qs)))]

@check('mission_routes', ['MIS-ROUTE-01'], 'static', kinds=('mission',))
def mission_routes(c):
    """Main attack routes (manifest 'routes', else player start to every computer start) keep at least
    lanes.MIS_ROUTE_MIN cells of local width along the army path, outside ramps and the named chokes (manifest 'chokes')."""
    from sc2forge import pathing as PT
    lanes, lv, hg, starts, walk = _lane_input(c)
    routes = [(r[0], tuple(r[1]), tuple(r[2])) for r in c.manifest.get('routes') or []]
    if not routes:
        us = _user_starts(c); comp = [tuple(p['start']) for p in c.manifest.get('players', []) if p.get('control') == 'computer' and p.get('start')]
        routes = [('start to %s' % (b,), us[0], b) for b in comp] if us else []
    if not routes: return [W('no routes to measure')]
    ex = [(r['x'], r['y'], 4.0 + r['w']) for r in PT.ramp_list(c.map.terrain_xml())] + [(x, y, r) for _, x, y, r in c.manifest.get('chokes') or []]
    out = []; ok = []
    for name, a, b in routes:
        r = lanes.mission_route(walk, a, b, ex)
        if r['min'] < lanes.MIS_ROUTE_MIN: out.append(F('route %s: only %.0f wide at %d,%d (outside ramps and named chokes; need %.0f)' % (name, r['min'], r['x'], r['y'], lanes.MIS_ROUTE_MIN)))
        else: ok.append('%s %.0f' % (name, r['min']))
    return out or [P('%d routes at least %.0f wide outside ramps and named chokes: %s' % (len(routes), lanes.MIS_ROUTE_MIN, '; '.join(ok)))]

def _lane_input(c):
    from sc2forge import lanes
    lv, hg = c.map.heightmap(); lv = np.asarray(lv, int)
    starts = [(o['x'], o['y']) for o in c.objs if o['tag'] == 'ObjectPoint' and o['type'] == 'StartLoc']
    walk = lanes.walk_cells(lv, hg, c.res, c.mi['playable'])
    return lanes, lv, hg, starts, walk

@check('main_restraint', ['LAD-MAIN-01'], 'static', kinds=('ladder',))
def main_restraint(c):
    lanes, lv, hg, starts, walk = _lane_input(c)
    if not starts: return [W('no start locations')]
    dd = [(d['type'], d['x'], d['y']) for d in c.doodads]; bad = []; counts = []
    for s in starts:
        sol = lanes.main_solid_doodads(lanes.main_mask(lv, hg, s), dd); counts.append(len(sol))
        if len(sol) > lanes.MAIN_SOLID_MAX:
            kinds = sorted({t for t, *_ in sol})
            bad.append('main at %.0f,%.0f: %d solid doodads deeper than %.0f cells inside (%s)' % (s[0], s[1], len(sol), lanes.MAIN_DEPTH, ', '.join(kinds[:5])))
    if bad: return [F('; '.join(bad[:2]) + ' - Blizzard mains keep the build space to flat trims/decals (33 maps: at most 3, 2025 pool at most 1; limit %d)' % lanes.MAIN_SOLID_MAX)]
    return [P('mains keep their build space clear: %s solid doodads deeper than %.0f cells (limit %d)' % (counts, lanes.MAIN_DEPTH, lanes.MAIN_SOLID_MAX))]

@check('central_routes', ['LAD-ROUTE-01'], 'static', kinds=('ladder',))
def central_routes(c):
    lanes, lv, hg, starts, walk = _lane_input(c)
    if len(starts) < 2: return [W('fewer than two start locations')]
    s1, s2 = lanes.farthest_starts(starts); rs = lanes.central_routes(walk, s1, s2)
    if not rs: return [W('no ground route across the midline found between %s and %s' % (s1, s2))]
    widest = max(r['min'] for r in rs)
    desc = ', '.join('%.0f (at %d,%d)' % (r['min'], r['x'], r['y']) for r in rs)
    if widest < lanes.ROUTE_MIN:
        return [F('central routes too narrow: narrowest point per route %s; the widest route must keep >= %.0f cells everywhere (Blizzard 33 maps: >= 8, 2025 pool median 11.5, Rimegate LE had 6/6/6)' % (desc, lanes.ROUTE_MIN))]
    if widest < lanes.ROUTE_GOOD: return [W('widest central route only %.0f wide (routes %s; 2025 pool mostly 10-14)' % (widest, desc))]
    return [P('%d central routes, narrowest points %s (widest route %.0f >= %.0f)' % (len(rs), desc, widest, lanes.ROUTE_GOOD))]

@check('outline_shape', ['LAD-OUTLINE-01'], 'static', kinds=('ladder',))
def outline_shape(c):
    lanes, lv, hg, starts, walk = _lane_input(c)
    o = lanes.outline(lv, hg, walk, c.mi['playable'], [(d['type'], d['x'], d['y']) for d in c.doodads]); out = []
    if o['walkable'] > 0.92: out.append(F('%.0f %% of the playable rectangle is walkable: a plain box; current pool maps shape the outline with void/cliffs (Blizzard 67-90 %%)' % (100 * o['walkable'])))
    if o['bare_pits']: out.append(F('undressed void pits inside the map (black holes on the minimap): %s - every Blizzard pit under 40 cells carries a doodad within %.0f cells' % (o['bare_pits'][:4], lanes.VOID_DRESS)))
    return out or [P('shaped outline: %.0f %% walkable, %.0f %% border void, no bare pits' % (100 * o['walkable'], 100 * o['border_void']))]


def _code_only(script):
    return re.sub(r'//[^\n]*', '', script)

@check('live_counters', ['MIS-COUNTER-01'], 'static', kinds=('mission',))
def live_counters(c):
    s = _code_only(c.script); out = []
    if re.search(r'\bObjectiveSetName\s*\(', s): out.append(F('the script renames an objective (ObjectiveSetName); show progress with a live counter (MapProject.counter)'))
    cs = c.manifest.get('counters') or []
    for k in cs:
        i = k['index']
        if not re.search(r'vsf_CounterShow\(%d,' % i, s): out.append(F('counter "%s" is declared but never shown (vsf_CounterShow(%d, ...))' % (k['title'], i)))
        if not re.search(r'vsf_CounterSet\(%d,' % i, s): out.append(F('counter "%s" is never updated (vsf_CounterSet(%d, ...)); a counter that stays at 0 is not live' % (k['title'], i)))
    return out or [P('%d live counters shown and updated; no objective is renamed for progress' % len(cs))]

@check('timer_expiry', ['MIS-TIMER-01'], 'static', kinds=('mission',))
def timer_expiry(c):
    s = _code_only(c.script); out = []
    n = len(re.findall(r'\bTimerWindowCreate\s*\(', s))
    if n != 1: out.append(F('%d TimerWindowCreate calls; visible timers must use vsf_CountdownStart so each one has an expiry handler' % (n - 1)))
    cds = c.manifest.get('countdowns') or []
    for k in cds:
        h = k['handler']
        if not re.search(r'vsf_CountdownStart\(%d,[^;]*"%s"\)' % (k['index'], h), s): out.append(F('countdown "%s" is declared but never started with its handler %s' % (k['title'], h)))
        body = re.search(r'bool %s \([^)]*\) \{(.*?)\n\}' % h, s, re.S)
        b = re.sub(r'\s|if\s*\(!runActions\)\{returntrue;\}', '', body.group(1)) if body else ''
        if not body: out.append(F('countdown "%s" has no expiry handler %s' % (k['title'], h)))
        elif b in ('', 'returntrue;'): out.append(F('countdown "%s": the expiry handler %s does nothing; a visible countdown must do what it announced' % (k['title'], h)))
    return out or [P('%d visible countdowns, each with an expiry handler that acts' % len(cds))]

@check('script_points', ['GEN-BOUNDS-03'], 'static', kinds=('mission',))
def script_points(c):
    L, B, R, T = c.manifest.get('playable') or [0, 0, 9999, 9999]; bad = []; n = 0
    for x, y in re.findall(r'\bPoint\(\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*\)', _code_only(c.script)):
        n += 1; x, y = float(x), float(y)
        if not (L + 1 <= x <= R - 1 and B + 1 <= y <= T - 1): bad.append('%g,%g' % (x, y))
    if bad: return [F('%d script points outside the playable bounds (spawns, pings, drop pads, targets): %s' % (len(bad), ', '.join(bad[:6])))]
    return [P('%d script points inside the playable bounds' % n)]

_REFS = None
def _refs():
    global _REFS
    if _REFS is None: _REFS = json.load(open(os.path.join(ROOT, 'tools', 'lib', 'sc2forge', 'data', 'sc2_catalog_refs.json')))
    return _REFS
CUSTOM_CATS = (('CUnit', 'units'), ('CAbil', 'abilities'), ('CEffect', 'effects'), ('CBehavior', 'behaviors'), ('CButton', 'buttons'),
               ('CWeapon', 'weapons'), ('CActor', 'actors'), ('CModel', 'models'), ('CMover', 'movers'))
STANDARD_KEYS = set('MSHPA')   # Move, Stop, Hold Position, Patrol, Attack on row 0 of every unit card

def morph_form_of(cat, u):
    """The custom unit whose actor serves custom unit u as a morph form (Blizzard: the Queen actor creates itself on
    UnitBirth.QueenBurrowed; there is no QueenBurrowed actor). Needs a custom CAbilMorph that turns into u and a custom
    CActorUnit with an On Terms="UnitBirth.<u>" Send="Create"."""
    morphs = any(any(i.get('Unit') == u for i in el.iter('InfoArray')) for el in cat['abilities'].values() if el.tag == 'CAbilMorph')
    if not morphs: return None
    for i, el in cat['actors'].items():
        if el.tag == 'CActorUnit' and any((on.get('Terms') or '') == 'UnitBirth.' + u and (on.get('Send') or '') == 'Create' for on in el.findall('On')):
            return el.get('unitName')
    return None

def embedded_overrides(c):
    """Stock entries a StarSkillForge mod EMBEDDED in this map overrides on purpose (manifest mod.embedded, each entry
    preceded by '<!-- override: reason -->' as the mod writes it; the mod itself passes tools/checks/check_mod.py
    GEN-MOD-02). Only these are taken out of the custom-catalog checks, and custom_content still requires each to be
    an existing stock id with a stated reason. {(family, id): reason}."""
    if not (c.manifest.get('mod') or {}).get('embedded'): return {}
    out = {}
    for name, data in c.files.items():
        if not (name.startswith('Base.SC2Data\\GameData\\') and name.endswith('.xml')): continue
        for r, tag, i in re.findall(r'<!-- override: ([^>]*?) -->\s*<(\w+) (?:default="1" )?id="([^"]+)"', data.decode('utf-8', 'replace')):
            out[(tag, i)] = r.strip()
    return out

def custom_catalog(c):
    """Map GameData entries: {category: {id: element}} and parse errors (shared by custom_content and object_ids).
    Declared stock overrides of an embedded mod (embedded_overrides) are not custom entries."""
    cat = {k: {} for _, k in CUSTOM_CATS}; errs = []; ov = embedded_overrides(c)
    for name, data in c.files.items():
        if not (name.startswith('Base.SC2Data\\GameData\\') and name.endswith('.xml')): continue
        try: root = ET.fromstring(data)
        except ET.ParseError as e: errs.append('%s does not parse: %s' % (name, e)); continue
        for el in root:
            if (el.tag, el.get('id')) in ov: continue
            for pre, k in CUSTOM_CATS:
                if el.tag.startswith(pre) and el.get('id'): cat[k][el.get('id')] = el
    return cat, errs

def _strings(c, fname):
    t = c.files.get('enUS.SC2Data\\LocalizedData\\' + fname, b'').decode('utf-8', 'replace'); d = {}
    for line in t.splitlines():
        if '=' in line: k, v = line.split('=', 1); d[k] = v
    return d

@check('custom_content', ['GEN-CUSTOM-01', 'SC2-CUSTOM-CONTENT-FREELY'], 'static')
def custom_content(c):
    """Custom catalog data resolves (GEN-CUSTOM-01): the GameData XML parses; every custom CUnit has exactly one
    CActorUnit with unitName = its id; every parent, ability, weapon, effect, behavior, button face, model and actor link
    resolves to the map's own data or to a stock id (names-only data/sc2_catalog_refs.json); icons are stock btn-*.dds
    paths or files in the archive; units, buttons, abilities and buffs have name strings, buttons a tooltip and a
    hotkey, unique on each custom card and not one of M/S/H/P/A; an ability that costs energy sits on a unit with an
    energy pool; a new id does not collide with a stock id; attachments carry a known attach site operation.
    Static only: whether the editor loads the data is not proven here."""
    cat, errs = custom_catalog(c); R = _refs(); ids = _ids(); out = [F(e) for e in errs]
    ov = embedded_overrides(c)
    if ov:
        from check_mod import STOCK_DEFAULTS                      # Blizzard's default="1" templates (CUpgrade ZergGroundArmors -> Level1-3)
        stockall = set(ids['units']) | set(ids['abilities']) | set(ids['upgrades']) | {x for _, k in CUSTOM_CATS for x in R.get(k, [])} | {x for v in STOCK_DEFAULTS.values() for x in v}
        stockall |= set(json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib', 'sc2forge', 'data', 'mp_requirements.json')))['requirements'])   # CRequirement ids of the multiplayer stack (Blizzard data)
        for (tag, i), why in sorted(ov.items()):
            if i not in stockall: out.append(F('embedded mod overrides %s %s, which is not a stock id (a typo would create a new entry)' % (tag, i)))
            if len(why) < 10: out.append(F('embedded mod overrides %s %s without a stated reason' % (tag, i)))
    mine = {k: set(v) for k, v in cat.items()}
    if not any(mine[k] for k in mine if k != 'units') and not mine['units']:
        return out or [P('no custom catalog data in this map')]
    stockset = {k: set(R.get(k, [])) for _, k in CUSTOM_CATS}
    stockset['units'] |= set(ids['units']); stockset['abilities'] |= set(ids['abilities'])
    have = lambda k, i: i in mine[k] or i in stockset[k]
    files_lower = {n.lower() for n in c.files}
    icon_ok = lambda p: p.lower() in set(R['icons']) or p.lower() in files_lower
    gs, hk = _strings(c, 'GameStrings.txt'), _strings(c, 'GameHotkeys.txt')
    declared_ov = {(d.get('cls'), d.get('id')) for d in c.manifest.get('custom', []) if d.get('kind') == 'override'}
    for k, s in mine.items():
        for i in s:
            if any(cls and cls.startswith(pre) and oid == i for cls, oid in declared_ov
                   for pre, kk in CUSTOM_CATS if kk == k):
                continue    # declared stock override (e.g. ProtossBuild slot, Probe card button)
            if i in stockset[k] and k != 'actors' or (k == 'actors' and i in stockset['actors'] and i not in mine['units']):
                out.append(F('custom %s id %s collides with a stock id' % (k[:-1], i)))
    for k, s in mine.items():
        for i in s:
            par = cat[k][i].get('parent')
            if par and k == 'movers' and par in ('MissileDefault', 'MissileGround', 'MissileAir'):
                continue    # stock mover templates (core MoverData), not in the names-only refs
            if par and not have(k, par): out.append(F('%s %s: parent %s does not resolve' % (k[:-1], i, par)))
    # removed parent abilities (Blizzard arrays remove by slot): the slot must exist in the merged stock array of the
    # parent and hold the ability the build asked to remove (manifest custom[].removed_abilities)
    from sc2forge.custom import abil_arrays
    asked = {d['id']: {i: a for i, a in d.get('removed_abilities', [])} for d in c.manifest.get('custom', []) if d.get('kind') == 'unit'}
    for i, el in cat['units'].items():
        par = el.get('parent'); stock_arr = abil_arrays().get(par, [])
        for ab in el.findall('AbilArray'):
            if ab.get('removed') != '1': continue
            k = int(ab.get('index', '-1')); want = asked.get(i, {}).get(k)
            if not (0 <= k < len(stock_arr)) or not stock_arr[k]: out.append(F('unit %s removes AbilArray slot %d, which %s does not have' % (i, k, par)))
            elif want is None: out.append(F('unit %s removes AbilArray slot %d (%s) without naming the ability in the build' % (i, k, stock_arr[k])))
            elif stock_arr[k] != want: out.append(F('unit %s removes slot %d = %s, but the build asked to remove %s' % (i, k, stock_arr[k], want)))
    actors_for = collections.defaultdict(list)
    for i, el in cat['actors'].items():
        if el.tag == 'CActorUnit': actors_for[el.get('unitName')].append(i)
        m = el.find('Model')
        if m is not None and not have('models', m.get('value')): out.append(F('actor %s: model %s does not resolve' % (i, m.get('value'))))
        if el.get('parent') == 'ModelAddition':
            hs = el.find('HostSiteOps')
            if hs is None or not all(o in R['actors'] or o.startswith('SOpAttach') for o in hs.get('Ops', '').split()):
                out.append(F('attachment actor %s has no known attach site operation' % i))
    energy_cost = {i for i, el in cat['abilities'].items() if any(v.get('index') == 'Energy' for v in el.iter('Vital'))}
    def has_energy(u, depth=0):
        el = cat['units'].get(u)
        if el is None: return u in set(R['energy_units'])
        e = el.find('EnergyMax')
        if e is not None: return float(e.get('value', 0)) > 0
        return depth < 8 and bool(el.get('parent')) and has_energy(el.get('parent'), depth + 1)
    for u, el in cat['units'].items():
        if ('CUnit', u) in declared_ov: continue    # declared stock override (builder card button)
        if el.get('parent') == 'MISSILE': continue    # projectile ammo unit, drawn by its missile actor
        if not actors_for.get(u) and morph_form_of(cat, u): continue    # a burrowed/morph form served by its base unit's actor
        if len(actors_for.get(u, [])) != 1: out.append(F('custom unit %s has %d unit actors (needs exactly one with unitName=%s)' % (u, len(actors_for.get(u, [])), u)))
        if not gs.get('Unit/Name/' + u): out.append(F('custom unit %s has no Unit/Name string' % u))
        for a in el.iter('AbilArray'):
            if a.get('Link') and not have('abilities', a.get('Link')): out.append(F('unit %s: ability %s does not resolve' % (u, a.get('Link'))))
            if a.get('Link') in energy_cost and not has_energy(u): out.append(F('unit %s: ability %s costs energy but the unit has no energy pool' % (u, a.get('Link'))))
        for w in el.iter('WeaponArray'):
            if w.get('Link') and not have('weapons', w.get('Link')): out.append(F('unit %s: weapon %s does not resolve' % (u, w.get('Link'))))
        keys = collections.Counter()
        for b in el.iter('LayoutButtons'):
            if b.get('removed'): continue
            f, ac = b.get('Face'), (b.get('AbilCmd') or '').split(',')[0]
            if f and not have('buttons', f): out.append(F('unit %s: button face %s has no CButton' % (u, f)))
            if ac and not have('abilities', ac): out.append(F('unit %s: command %s does not resolve' % (u, ac)))
            if f in mine['buttons']:
                key = hk.get('Button/Hotkey/' + f, '')
                if not key: out.append(F('custom button %s on %s has no hotkey' % (f, u)))
                elif key in STANDARD_KEYS: out.append(F('custom button %s on %s uses the standard command key %s' % (f, u, key)))
                keys[key] += 1
        dup = [k for k, n in keys.items() if k and n > 1]
        if dup: out.append(F('unit %s: custom buttons share hotkeys %s' % (u, dup)))
    # Custom target abilities must be usable on a target as intended: range, effect,
    # button on the caster's card, energy cost within the caster's pool.
    for i, el in cat['abilities'].items():
        if el.tag != 'CAbilEffectTarget' or (el.tag, i) in declared_ov: continue
        rng = el.find('Range')
        if rng is None or float(rng.get('value', 0)) <= 0:
            out.append(F('target ability %s has no positive Range: it cannot be cast on a target' % i))
        if not any(e.get('value') for e in el.iter('Effect')):
            out.append(F('target ability %s has no Effect: casting it does nothing' % i))
        # Point-target chain: a declared point ability (manifest target=point, like PsiStorm)
        # must be selectable on empty ground. Required SearchFilters (Ground/Air/Visible...)
        # are AND conditions on a unit target, so the ground point cannot be chosen; stock
        # point abilities use '-;exclusions' and Launch/ImpactLocation TargetPoint.
        decl = next((d for d in c.manifest.get('custom', []) if d.get('kind') == 'ability' and d.get('id') == i), {})
        if decl.get('target') == 'point':
            # Stock-template diff (PsiStorm/FungalGrowth/EMP/ForceField on mobile casters,
            # ScannerSweep/CalldownMULE/MassRecall on structures): Effect, Range, Arc,
            # CursorEffect, Cost, CmdButtonArray Execute, no unit-demanding TargetFilters.
            # The field that silently breaks manual ground selection on a caster that
            # cannot turn (structure, Turnable=0) is a missing Arc: mobile casters turn
            # to face the point, structures cannot, so stock structure point abilities
            # carry Arc=360. A script order casts anyway - only the player cursor fails.
            arc = el.find('Arc')
            if arc is None or float(arc.get('value', 0)) < 360:
                out.append(F('point ability %s: Arc %s, stock structure point abilities (ScannerSweep, '
                             'CalldownMULE, MassRecall) carry Arc=360; without it a caster that cannot '
                             'turn can select practically no ground point manually (MIS-CUSTOM-07)'
                             % (i, arc.get('value') if arc is not None else 'missing')))
            for stage_field in ('PrepTime', 'CastIntroTime', 'FinishTime'):
                sf_el = el.find(stage_field)
                if sf_el is None or float(sf_el.get('value', 0)) <= 0:
                    out.append(F('point ability %s: %s missing/zero - a zero-duration stage chain '
                                 'applies its effect without reliably dispatching ability-stage '
                                 'trigger events, so script reactions (reveal/ping/cast counter) '
                                 'never fire although the effect lands (MIS-CUSTOM-07)' % (i, stage_field)))
            if el.find('CursorEffect') is None:
                out.append(F('point ability %s: no CursorEffect, stock point abilities (PsiStorm, '
                             'FungalGrowth, EMP) show the area cursor (MIS-CUSTOM-07)' % i))
            _cur = el.find('CursorEffect')
            if _cur is not None:
                _eff_ids = {e.get('value') for e in el.iter('Effect')}
                if _cur.get('value') in _eff_ids:
                    out.append(F('point ability %s: CursorEffect is the cast Effect itself - '
                                 'pointing the cursor runs the effect for free (reveal/mark/damage '
                                 'before cast, cost or cooldown); use a separate no-op cursor '
                                 'search effect (MIS-CUSTOM-07)' % i))
                _seen, _stack = set(), [_cur.get('value')]
                while _stack:
                    _cid = _stack.pop()
                    if _cid in _seen: continue
                    _seen.add(_cid)
                    _cel = cat['effects'].get(_cid)
                    if _cel is None: continue
                    if _cel.tag in ('CEffectApplyBehavior', 'CEffectDamage', 'CEffectModifyUnit'):
                        out.append(F('point ability %s: cursor effect chain reaches %s (%s), so '
                                     'targeting alone applies it for free; cursor chain must be '
                                     'a no-op search (MIS-CUSTOM-07)' % (i, _cid, _cel.tag)))
                    for _ch in _cel.iter():
                        for _at in ('value', 'Effect'):
                            if _ch.get(_at): _stack.append(_ch.get(_at))
            if not any(b.get('index') == 'Execute' for b in el.iter('CmdButtonArray')):
                out.append(F('point ability %s: no CmdButtonArray Execute like stock PsiStorm '
                             '(MIS-CUSTOM-07)' % i))
            tf = el.find('TargetFilters')
            if tf is not None and tf.get('value', '').split(';', 1)[0].strip() not in ('', '-'):
                out.append(F('point ability %s: TargetFilters %r demands a unit target, empty ground '
                             'cannot be selected; stock point abilities omit it or use \'-;exclusions\' '
                             '(MIS-CUSTOM-07)' % (i, tf.get('value'))))
            for e in el.iter('Effect'):
                eel = cat['effects'].get(e.get('value'))
                if eel is None: continue
                if eel.tag == 'CEffectEnumArea':
                    sf = eel.find('SearchFilters'); sfv = sf.get('value', '') if sf is not None else ''
                    req = sfv.split(';', 1)[0].strip()
                    if req not in ('', '-'):
                        out.append(F('point ability %s: effect %s SearchFilters %r requires %s, so empty ground '
                                     'cannot be selected; use \'-;exclusions\' like stock PsiStorm (MIS-CUSTOM-07)'
                                     % (i, e.get('value'), sfv, req)))
                    for loc in ('LaunchLocation', 'ImpactLocation'):
                        le = eel.find(loc)
                        if le is None or le.get('Value') != 'TargetPoint':
                            out.append(F('point ability %s: effect %s has no %s TargetPoint, the area would not '
                                         'centre on the chosen ground point (MIS-CUSTOM-07)' % (i, e.get('value'), loc)))
        cost = max([float(v.get('value', 0)) for v in el.iter('Vital') if v.get('index') == 'Energy'] or [0])
        for u, uel in cat['units'].items():
            if i not in [a.get('Link') for a in uel.iter('AbilArray')]: continue
            faces = [b.get('Face') for b in uel.iter('LayoutButtons') if not b.get('removed')]
            if i not in faces:
                out.append(F('target ability %s is on %s but has no command-card button there: the player cannot cast it' % (i, u)))
            em = uel.find('EnergyMax')
            if cost and em is not None and float(em.get('value', 0)) < cost:
                out.append(F('target ability %s costs %g energy but %s has EnergyMax %s: it can never be cast'
                             % (i, cost, u, em.get('value'))))
    for i, el in cat['abilities'].items():
        if (el.tag, i) in declared_ov: continue    # declared stock override (build slot)
        if not gs.get('Abil/Name/' + i): out.append(F('custom ability %s has no Abil/Name string' % i))
        for e in el.iter('Effect'):
            if e.get('value') and not have('effects', e.get('value')): out.append(F('ability %s: effect %s does not resolve' % (i, e.get('value'))))
        for b in el.iter('CmdButtonArray'):
            f = b.get('DefaultButtonFace')
            if f and not have('buttons', f): out.append(F('ability %s: button %s does not resolve' % (i, f)))
    for i, el in cat['effects'].items():
        for t in list(el.iter('EffectArray')) + list(el.iter('AreaArray')):
            v = t.get('value') or t.get('Effect')
            if v and not have('effects', v): out.append(F('effect %s: effect %s does not resolve' % (i, v)))
        for t in el.iter('Behavior'):
            if t.get('value') and not have('behaviors', t.get('value')): out.append(F('effect %s: behavior %s does not resolve' % (i, t.get('value'))))
    for i, el in cat['behaviors'].items():
        if not gs.get('Behavior/Name/' + i): out.append(F('custom behavior %s has no Behavior/Name string' % i))
        ic = el.find('InfoIcon')
        if ic is not None and not icon_ok(ic.get('value', '')): out.append(F('behavior %s: icon %s is no stock icon and not imported' % (i, ic.get('value'))))
    for i, el in cat['buttons'].items():
        if not gs.get('Button/Name/' + i) or not gs.get('Button/Tooltip/' + i): out.append(F('custom button %s lacks a name or tooltip string' % i))
        ic = el.find('Icon')
        if ic is None or not icon_ok(ic.get('value', '')): out.append(F('button %s: icon %s is no stock icon and not imported' % (i, None if ic is None else ic.get('value'))))
    for i, el in cat['models'].items():
        mp = el.find('Model')
        if mp is not None and mp.get('value') and mp.get('value').lower().replace('/', '\\') not in files_lower:
            out.append(F('model %s: imported model file %s is not shipped in the map archive (ship it with asset()/imported_model data=)' % (i, mp.get('value'))))
    # Wireframe layers: Image arrays merge by index across actor inheritance, so an
    # unindexed custom Image appends under the stock parent wireframe (two stacked).
    for i, el in cat['actors'].items():
        if el.tag != 'CActorUnit': continue
        for tag in ('Wireframe', 'GroupIcon', 'WireframeShield'):
            for im in el.findall(tag + '/Image'):
                if im.get('index') is None:
                    out.append(F('actor %s: %s Image %s has no index, so it appends to the inherited parent '
                                 'wireframe instead of replacing it (two wireframes stacked); use index="0" '
                                 '(shield states 0..2) (MIS-CUSTOM-07)' % (i, tag, im.get('value'))))
    # Distinct models (MIS-CUSTOM-07): different custom entities never share one model.
    # Tint/scale alone do not make a reused model a different thing, and the model must
    # read as the entity's faction/role (a Protoss crystal is not a Zerg structure).
    _models = {d['id']: d for d in c.manifest.get('custom', []) if d.get('kind') == 'model'}
    _seen = {}
    for d in c.manifest.get('custom', []):
        if d.get('kind') != 'unit' or d.get('morph_of') or not d.get('model'): continue
        md = _models.get(d['model']) or {}
        key = md.get('imported') or md.get('base') or d['model']
        if key in _seen:
            # Reuse is allowed with a declared story fit (MIS-CUSTOM-07, model_reuse):
            # a MODEL_REUSE line naming this unit with a 40+ character justification.
            _just = any(d['id'] in ln and len(ln.split('::')[-1].strip()) >= 40
                        for ln in _brief_multi(c, 'MODEL_REUSE'))
            if not _just:
                out.append(F('custom units %s and %s share the same model %s: a new distinct, faction-readable model per custom entity is preferred (reimported/composed stock model); reuse only with a declared story fit (MODEL_REUSE: %s :: <reused from> :: <justification, 40+ characters>); tint or scale alone does not distinguish them (MIS-CUSTOM-07)' % (_seen[key], d['id'], key, d['id'])))
        else:
            _seen[key] = d['id']
    # In-game catalog (MIS-CUSTOM-07): every custom unit/structure is added to the help
    # panel (TechTreeUnitHelp, as stock campaigns add unit types) and pointed to at a
    # fitting moment (tutorial/hint naming it), so players can look it up in game.
    if c.kind == 'mission':
        purposes = _brief_multi(c, 'CUSTOM_PURPOSE')
        for u in mine['units']:
            if ('CUnit', u) in declared_ov: continue
            if cat['units'][u].get('parent') == 'MISSILE': continue
            if morph_form_of(cat, u): continue
            # Mission purpose (MIS-CUSTOM-07): showcase-only custom content does not
            # belong in a campaign mission; the brief must state which objective or
            # signature mechanic it serves and why it is placed vs producible.
            if not any(p.startswith(u + ' ::') and len(p.split('::')) >= 3 and len(p) > len(u) + 40 for p in purposes):
                out.append(F('custom unit %s has no mission purpose: add CUSTOM_PURPOSE: %s :: <objective/mechanic it serves> :: <why the mission needs it, placed vs producible> to the brief, or remove it - a showcase probe (e.g. placed defence in an assault mission) is not mission content (MIS-CUSTOM-07)' % (u, u)))
            if ('TechTreeUnitHelp(' not in c.script) or ('"%s"' % u not in c.script):
                out.append(F('custom unit %s has no in-game catalog entry: call TechTreeUnitHelp(player, "%s", true) so it appears in the help panel (MIS-CUSTOM-07)' % (u, u)))
            else:
                # Pointer per unit, after the intro, naming the catalogue itself: a hint
                # fired before the intro cinematic is never seen, and a generic hint
                # elsewhere does not point at this entry.
                _name = next((d.get('name') for d in c.manifest.get('custom', []) if d.get('id') == u), u)
                _hints = [m.start() for m in re.finditer(r'HelpPanelAdd(?:Tutorial|Hint)\([^;]*' + re.escape(_name or u), c.script)]
                _intro = c.script.find('vsf_PlayCinematic_intro()')
                if not _hints:
                    out.append(F('custom unit %s is in the catalog but no tutorial/hint names it (%s): add HelpPanelAddTutorial naming it and the help catalogue at a fitting moment (MIS-CUSTOM-07)' % (u, _name)))
                elif _intro >= 0 and all(h < _intro for h in _hints):
                    out.append(F('custom unit %s catalogue hint fires before the intro cinematic and is never seen: point to the help catalogue entry after the intro (MIS-CUSTOM-07)' % u))
                elif 'help catalogue' not in c.script.lower() and 'help panel' not in c.script.lower():
                    out.append(F('custom unit %s hint never mentions the help catalogue/panel: the player must learn where the entry is (MIS-CUSTOM-07)' % u))
            # Catalogue text scope: general unit description (role/abilities/counters),
            # not mission specifics (objective, place, story consequence).
            _desc = next((d.get('description') or '' for d in c.manifest.get('custom', []) if d.get('id') == u), '')
            if _desc and re.search(r'\b(destroy all|beachhead|fleet can land|this mission|objective)\b', _desc, re.I):
                out.append(F('custom unit %s catalogue description is mission-specific (%r): write a general unit description - role, abilities, strengths and counters - mission context belongs in objectives/hints (MIS-CUSTOM-07)' % (u, _desc[:80])))
    # Custom ability icon distinct from its caster unit/building icon (MIS-CUSTOM-07):
    # reusing the building button for its ability reads as the building, not the ability.
    _unit_icons = {}
    for d in c.manifest.get('custom', []):
        if d.get('kind') == 'unit' and d.get('icon'): _unit_icons[d['id']] = d['icon']
    for aid, el in cat['abilities'].items():
        _btn = cat.get('buttons', {}).get(aid)
        _icon = None
        if _btn is not None:
            _ie = _btn.find('Icon'); _icon = _ie.get('value') if _ie is not None else None
        if _icon and _icon in _unit_icons.values():
            out.append(F('custom ability %s reuses a unit/building icon %s: every custom ability gets its own fitting icon, distinct from its caster (MIS-CUSTOM-07)' % (aid, _icon)))
    # Ranged custom weapons and custom abilities need visible feedback
    # (MIS-CUSTOM-07): a custom weapon must launch a missile (visible
    # projectile) or be declared hitscan in the brief; a custom target
    # ability effect needs an FX actor, else damage lands invisibly.
    _actor_text = ' '.join(ET.tostring(el, encoding='unicode') for el in cat['actors'].values())
    for wid, el in cat.get('weapons', {}).items():
        eff = el.find('Effect')
        ev = eff.get('value') if eff is not None else None
        eel = cat['effects'].get(ev)
        if eel is None or eel.tag != 'CEffectLaunchMissile':
            if not any(p.startswith(wid + ' ::') for p in _brief_multi(c, 'HITSCAN_OK')):
                out.append(F('custom weapon %s has no visible projectile: its effect %s is not a '
                             'CEffectLaunchMissile chain (missile unit/model/actor + attack action), so ranged '
                             'attacks land invisibly; use custom_missile_weapon or declare HITSCAN_OK: %s :: <reason> '
                             'in the brief (MIS-CUSTOM-07)' % (wid, ev, wid)))
    for aid, el in cat['abilities'].items():
        if el.tag != 'CAbilEffectTarget':
            continue
        effs = [e.get('value') for e in el.iter('Effect') if e.get('value')]
        if effs and not any(('Effect.%s.' % e) in _actor_text or ('Abil.%s.' % aid) in _actor_text for e in effs):
            out.append(F('custom ability %s has no visible/audible feedback: no actor listens to its effect %s; '
                         'add effect_fx (impact model + sound, behavior visual) so the cast is readable in game '
                         '(MIS-CUSTOM-07)' % (aid, effs[0])))
    # Valid mover/projectile/damage chain (MIS-CUSTOM-07): the MISSILE template sets
    # <Mover value="##id##"/>, so a custom ammo unit needs a CMoverMissile with its own
    # id (stock StalkerWeapon unit + mover). Without it the game spams "attempting to
    # launch with an invalid mover", no projectile flies and no damage lands.
    for i, el in cat['effects'].items():
        if el.tag != 'CEffectLaunchMissile':
            continue
        ammo = el.find('AmmoUnit'); ammo = ammo.get('value') if ammo is not None else None
        imp = el.find('ImpactEffect'); imp = imp.get('value') if imp is not None else None
        if not ammo or not have('units', ammo):
            out.append(F('launch effect %s: AmmoUnit %s does not resolve (MIS-CUSTOM-07)' % (i, ammo)))
        elif ammo in mine['units'] and ammo not in mine.get('movers', set()):
            out.append(F('launch effect %s: ammo unit %s has no CMoverMissile with id %s - the MISSILE '
                         'template sets Mover=##id##, so the game launches with an invalid mover, no '
                         'projectile and no damage; use custom_missile_weapon (MIS-CUSTOM-07)' % (i, ammo, ammo)))
        if imp and imp in mine['effects'] and cat['effects'][imp].tag != 'CEffectDamage':
            out.append(F('launch effect %s: ImpactEffect %s is %s, not damage (MIS-CUSTOM-07)'
                         % (i, imp, cat['effects'][imp].tag)))
        if ammo and not any(a.tag == 'CActorMissile' and a.get('unitName') == ammo for a in cat['actors'].values()):
            out.append(F('launch effect %s: no CActorMissile with unitName=%s, the projectile would be '
                         'invisible (MIS-CUSTOM-07)' % (i, ammo)))
    # Buildable custom structures (MIS-CUSTOM-07): declared buildable in the manifest
    # means the builder build ability has an InfoArray slot for the unit, the builder
    # command card has its button, and the unit carries a cost - else no worker can
    # build it and the tech tree lies.
    for d in c.manifest.get('custom', []):
        b = d.get('buildable') if d.get('kind') == 'unit' else None
        if not b:
            continue
        uid = d['id']
        abil = cat['abilities'].get(b['build_ability'])
        slot = None
        if abil is not None:
            slot = next((x for x in abil.findall('InfoArray') if x.get('index') == b['slot']), None)
        if slot is None or slot.get('Unit') != uid:
            out.append(F('buildable structure %s: %s has no InfoArray %s slot for it, no worker can '
                         'build it (MIS-CUSTOM-07)' % (uid, b['build_ability'], b['slot'])))
        builder = cat['units'].get(b['builder'])
        cmd = '%s,%s' % (b['build_ability'], b['slot'])
        if builder is None or not any(x.get('AbilCmd') == cmd for x in builder.iter('LayoutButtons')):
            out.append(F('buildable structure %s: builder %s command card has no %s button '
                         '(MIS-CUSTOM-07)' % (uid, b['builder'], cmd)))
        uel = cat['units'].get(uid)
        if uel is None or uel.find('CostResource') is None:
            out.append(F('buildable structure %s has no CostResource cost (MIS-CUSTOM-07)' % uid))
        if uid not in mine['buttons']:
            out.append(F('buildable structure %s has no build button face %s (MIS-CUSTOM-07)' % (uid, uid)))
        sp = uel.find('SubgroupPriority') if uel is not None else None
        if sp is None or float(sp.get('value', 99)) > 2:
            out.append(F('buildable structure %s has SubgroupPriority %s: drag selection would prefer it over '
                         'army units (stock buildings 2, units 5+); set it to 1-2 (MIS-CUSTOM-07)'
                         % (uid, None if sp is None else sp.get('value'))))
        act = cat['actors'].get(uid)
        pm = act.find('PlacementModel') if act is not None else None
        bm = act.find('BuildModel') if act is not None else None
        mdl = act.find('Model') if act is not None else None
        if act is not None and act.find('PlacementActorModel') is not None:
            out.append(F('buildable structure %s uses PlacementActorModel, which is not a unit-actor '
                         'field and is silently ignored; the stock field is PlacementModel '
                         '(PhotonCannon actor: PlacementModel=PhotonCannonPlacement) (MIS-CUSTOM-07)' % uid))
        for tag, el in (('PlacementModel', pm), ('BuildModel', bm)):
            if el is None or mdl is None or el.get('value') != mdl.get('value'):
                out.append(F('buildable structure %s %s %s is not its own model %s: the inherited stock '
                             'placement/construction hologram shows while placing/building (MIS-CUSTOM-07)'
                             % (uid, tag, None if el is None else el.get('value'),
                                None if mdl is None else mdl.get('value'))))
        gs = _strings(c, 'GameStrings.txt')
        for key in ('Unit/Name/%s' % uid, 'Button/Name/%s' % uid, 'Button/Tooltip/%s' % uid):
            v = gs.get(key, '')
            if not v or '  ' in v:
                out.append(F('buildable structure %s string %s is %r: build button needs a clean name and '
                             'tooltip like stock buildings (MIS-CUSTOM-07)' % (uid, key, v)))
        if act is not None and any((x.get('Send') or '').startswith('Create ') and (x.get('Send') or '').endswith('Build')
                                   and uid not in (x.get('Send') or '') for x in act.findall('On')):
            out.append(F('buildable structure %s creates a stock construction actor (Create <stock>Build): '
                         'bound to the stock unit it never finishes and its dark warp-in overlay stays on '
                         'the built structure, darker than preplaced; own BuildModel shows construction '
                         '(MIS-CUSTOM-07)' % uid))
        bn = gs.get('Button/Name/%s' % uid, '')
        if not re.match(r'(Warp In|Build|Morph Into|Train) ', bn):
            out.append(F('buildable structure %s build command name %r is not stock form '
                         '"Warp In <name>" (MIS-CUSTOM-07)' % (uid, bn)))
        bt = gs.get('Button/Tooltip/%s' % uid, '')
        if len(bt) > 180 or 'Build time' in bt or not re.match(r'(Warp in|Build|Morph into|Train) ', bt):
            out.append(F('buildable structure %s build tooltip %r is not stock form: short '
                         '"Warp in a <name>. <one role line>", cost/requirement/build time come from '
                         'unit and ability data in the UI, not prose (MIS-CUSTOM-07)' % (uid, bt)))
        if uel is not None and not any(x.get('index') == 'ArmySelect' and x.get('value') == '0' for x in uel.findall('FlagArray')):
            out.append(F('buildable structure %s has no explicit ArmySelect=0 FlagArray entry: an ArmySelect=1 inherited from a defence parent (PhotonCannon) makes box selection keep it with the army; '
                         'buildings stay out of army selection (MIS-CUSTOM-07)' % uid))
    # Role distinct from stock counterpart (MIS-CUSTOM-07): a custom structure cloned
    # from a stock defence must not be just a stronger copy - role declares the distinct
    # job and what it gives up vs the stock counterpart (e.g. no detector).
    for d in c.manifest.get('custom', []):
        if d.get('kind') == 'unit' and d.get('buildable'):
            _role = (d.get('role') or '').lower()
            if 'distinct' not in _role or 'no ' not in _role:
                out.append(F('buildable custom structure %s role %r does not declare how it differs from its stock counterpart and what it gives up: a stronger copy of a stock building is not a design (MIS-CUSTOM-07)' % (d['id'], d.get('role'))))
    # Same-race quality comparison + animation role audit declarations (MIS-CUSTOM-07):
    # every custom unit/structure of a known faction declares both in the brief; the
    # delivery gate must not silently skip them.
    if c.kind == 'mission':
        for field in ('QUALITY_COMPARISON', 'ANIMATION_AUDIT'):
            decl = ' '.join(_brief_multi(c, field))
            for u in mine['units']:
                if ('CUnit', u) in declared_ov: continue
                if cat['units'][u].get('parent') == 'MISSILE' or morph_form_of(cat, u):
                    continue
                if u not in decl:
                    out.append(F('custom unit %s has no %s declaration in the brief: compare it side by '
                                 'side with same-race stock and audit animations by role before delivery '
                                 '(MIS-CUSTOM-07)' % (u, field)))
    n = sum(len(v) for v in mine.values())
    return out or [P('%d custom catalog entries (%d units, %d abilities, %d models); every link, string, icon and hotkey resolves (static; editor loading unverified)'
                     % (n, len(mine['units']), len(mine['abilities']), len(mine['models'])))]

# ------------------------------------------------------------------ mission helpers: area buffs, revive timers, tints
def _fixed(v):
    try: return float(v)
    except (TypeError, ValueError): return None

@check('area_buffs', ['MIS-AREA-BUFF-01'], 'static', kinds=('mission',))
def area_buffs(c):
    """Area buff loops (MapProject.area_buff) behave as announced: the runtime loop stops when its source dies and ticks
    no faster than 0.25 s; every vsf_AreaBuffStart call has a radius in 0-30, an interval of at least 0.25 s, a known
    target player and a buff that the map defines with a name, a tooltip and a duration longer than the interval (a
    buff without duration never fades after a unit leaves the field; one shorter than the interval flickers). A stock
    buff cannot be measured offline and fails: define a custom one. Every declared loop is started."""
    s = _code_only(c.script); fn = _functions(c.script); out = []
    calls = re.findall(r'vsf_AreaBuffStart\(\s*(\d+),\s*[^;]*?,\s*([-\d.]+),\s*"(\w+)",\s*(\d+),\s*([-\d.]+)\);', _code_only(c.script.split('// Mission logic')[-1]))
    decl = c.manifest.get('area_buffs') or []
    if not calls and not decl: return [P('no area buff loops')]
    rt = fn.get('vsf_OnAreaBuff', (0, ''))[1]
    if 'UnitIsAlive(' not in rt: out.append(F('vsf_OnAreaBuff does not stop when the source dies (UnitIsAlive): a destroyed ward would keep its field'))
    per = re.search(r'TriggerAddEventTimePeriodic\(vsf_abTrig,\s*([\d.]+)', s)
    if not per or float(per.group(1)) < 0.25: out.append(F('the area buff loop is not periodic at 0.25 s or slower'))
    cat, _ = custom_catalog(c); strings = _strings(c, 'GameStrings.txt')
    players = {p['id'] for p in c.mi['players']} | {15}
    for k in decl:
        if not any(int(i) == k['index'] for i, *_ in calls): out.append(F('area buff "%s" is declared but never started' % k['key']))
    for i, r, beh, pl, iv in calls:
        r, iv = float(r), float(iv)
        if not 0 < r <= 30: out.append(F('area buff %s: radius %g outside 0-30' % (i, r)))
        if iv < 0.25: out.append(F('area buff %s: interval %g s below the 0.25 s loop' % (i, iv)))
        if int(pl) not in players: out.append(F('area buff %s targets player %s, who is not in the map' % (i, pl)))
        el = cat['behaviors'].get(beh)
        if el is None: out.append(F('area buff %s uses %s, which the map does not define (custom buff with a known duration needed)' % (i, beh))); continue
        d = el.find('Duration'); dur = _fixed(d.get('value')) if d is not None else None
        if not dur or dur <= 0: out.append(F('area buff %s: %s has no duration, so it never fades after a unit leaves the field' % (i, beh)))
        elif dur <= iv: out.append(F('area buff %s: %s lasts %g s, not longer than the %g s interval (flickers)' % (i, beh, dur, iv)))
        elif dur > iv + 3.0: out.append(F('area buff %s: %s lasts %g s, more than 3 s after the last tick (lingers long after the unit left)' % (i, beh, dur)))
        if not strings.get('Behavior/Name/' + beh) or not strings.get('Behavior/Tooltip/' + beh): out.append(F('area buff %s: %s has no name or tooltip string (the player must see what slows them)' % (i, beh)))
    return out or [P('%d area buff loops: each stops with its source and uses a named buff that fades after the interval' % len(calls))]

@check('revive_timers', ['MIS-REVIVE-01'], 'static', kinds=('mission',))
def revive_timers(c):
    """Revive timers (MapProject.revive) are announced and keep their promise: each declared revive is watched at
    mission start (vsf_ReviveWatch with its death trigger), the death trigger plays a voiced line before it starts the
    visible countdown, the countdown's expiry calls vsf_ReviveNow for that slot, the runtime creates the unit again and
    hides the timer window, the revive point is inside the playable area and the time is positive."""
    s = _code_only(c.script); fn = _functions(c.script); out = []
    decl = c.manifest.get('revives') or []
    if not decl: return [P('no revive timers')]
    rn = fn.get('vsf_ReviveNow', (0, ''))[1]
    if 'UnitCreate(' not in rn: out.append(F('vsf_ReviveNow creates no unit: the countdown would promise a revive that never happens'))
    if 'TimerWindowShow(' not in rn: out.append(F('vsf_ReviveNow leaves the timer window at 0:00 on screen'))
    if 'TriggerAddEventUnitDied(vsf_rvTrig' not in s: out.append(F('the revive watcher has no unit-died event'))
    L, B, R, T = c.manifest.get('playable') or [0, 0, 9999, 9999]
    for k in decl:
        i, died, h = k['index'], k['died'], k['handler']
        if not re.search(r'vsf_ReviveWatch\(%d,[^;]*"%s"\);' % (i, died), _code_only(c.script.split('// Mission logic')[-1])): out.append(F('revive "%s" is never watched (vsf_ReviveWatch at mission start)' % k['key']))
        body = fn.get(died, (0, None))[1]
        if body is None: out.append(F('revive "%s": death trigger %s missing' % (k['key'], died)))
        else:
            say, cd = body.find('vsf_Say('), body.find('vsf_CountdownStart(%d,' % k['countdown'])
            if say < 0: out.append(F('revive "%s": the death is not announced (no vsf_Say in %s)' % (k['key'], died)))
            if cd < 0: out.append(F('revive "%s": %s starts no visible countdown' % (k['key'], died)))
            elif 0 <= say and cd < say: out.append(F('revive "%s": the countdown starts before the announcing line' % k['key']))
        hb = fn.get(h, (0, ''))[1]
        if not re.search(r'vsf_ReviveNow\(%d\)' % i, hb): out.append(F('revive "%s": the countdown expiry %s does not revive (vsf_ReviveNow(%d))' % (k['key'], h, i)))
        x, y = k['point']
        if not (L + 1 <= x <= R - 1 and B + 1 <= y <= T - 1): out.append(F('revive "%s": point %g,%g outside the playable area' % (k['key'], x, y)))
        sec = _fixed(k.get('seconds'))
        if sec is not None and sec <= 0: out.append(F('revive "%s": time %s is not positive' % (k['key'], k['seconds'])))
    return out or [P('%d revive timers: announced, visible, and the expiry creates the unit again' % len(decl))]

@check('actor_messages', ['GEN-ACTOR-01'], 'static')
def actor_messages(c):
    """Actor messages are well formed: vsf_Tint sends SetTintColor through the unit's actor scope (model and
    attachments) and every tint, in the script (vsf_Tint calls, literal SetTintColor strings) and in custom actor data,
    has three integer channels 0-255 (the engine silently ignores a malformed message, so a shell stage would not show)."""
    s = _code_only(c.script); fn = _functions(c.script); out = []; n = 0
    if 'vsf_Tint' in fn and 'ActorScopeSend(ActorScopeFromUnit(' not in fn['vsf_Tint'][1]:
        out.append(F('vsf_Tint does not send to the unit actor scope (ActorScopeSend(ActorScopeFromUnit(u), ...))'))
    tints = [m for m in re.findall(r'vsf_Tint\(([^;]*)\);', _code_only(c.script.split('// Mission logic')[-1]))]
    for a in tints:
        parts = [p.strip() for p in a.rsplit(',', 3)]
        n += 1
        if len(parts) != 4 or not all(re.fullmatch(r'\d+', p) and int(p) <= 255 for p in parts[1:]): out.append(F('vsf_Tint(%s): channels must be three integers 0-255' % a[:60]))
    lit = re.findall(r'SetTintColor ([^"<>]*)"', s)
    for name, data in c.files.items():
        if name.startswith('Base.SC2Data\\GameData\\') and name.endswith('.xml'): lit += re.findall(r'SetTintColor ([^"<>]*)"', data.decode('utf-8', 'replace'))
    for v in lit:
        if not v.strip() or '+' in v or 'IntToString' in v: continue          # the runtime's own composed message
        n += 1
        v = v.strip()
        hdr = re.match(r'\{(\d+,\d+,\d+(?:,\d+)?)\s+(-?\d+(?:\.\d+)?)\}\s*(.*)$', v)   # Blizzard HDR form '{r,g,b intensity} [blend]'
        if v.startswith('{'):
            if not hdr: out.append(F('SetTintColor "%s" is not the Blizzard form {r,g,b intensity}' % v)); continue
            v = (hdr.group(1) + ' ' + hdr.group(3)).strip()
        bl = v.split()[1:]                                   # optional blend time (Blizzard: 'SetTintColor 180,255,180 0.125000')
        if len(bl) > 1 or (bl and not re.fullmatch(r'\d+(\.\d+)?', bl[0])): out.append(F('SetTintColor "%s" has a malformed blend time' % v)); continue
        ch = v.split()[0].split(',') if v else []
        if len(ch) not in (3, 4) or not all(re.fullmatch(r'\d+', x.strip()) and int(x) <= 255 for x in ch[:3]): out.append(F('SetTintColor "%s" is not r,g,b with integers 0-255' % v))
    return out or [P('%d tint messages, all r,g,b within 0-255 and sent to the unit actor scope' % n)]


# ================================================================ story delivery, mechanic variety, AI plan (2026-12-09)
# docs/knowledge/sc2-story-delivery.md, docs/knowledge/sc2-campaign-ai.md, docs/rules/missions.md MIS-SD-*, MIS-VAR-03, MIS-AI-03

def _cine_fns(script):
    """key -> body of every generated cinematic trigger (vsf_Cine_<key>)."""
    return {m.group(1): m.group(2) for m in re.finditer(r'^bool vsf_Cine_(\w+) \([^)]*\) \{\n(.*?)^\}', script, re.S | re.M)}

@check('story_delivery', ['MIS-SD-01', 'MIS-SD-02', 'MIS-SD-03', 'MIS-SD-04', 'MIS-STORY-03'], 'static', kinds=('mission',))
def story_delivery(c):
    """SC2 campaign story delivery (Blizzard: 49/49 missions open with an in-engine intro cinematic, 47/49 end with a
    victory cinematic, about 20 queued in-mission dialogue triggers each). FAILs BW-style delivery: lines only at the
    start, no cinematic, text-only or voice-only speech, no outro."""
    s = _code_only(c.script); out = []; fns = _functions(s); cines = _cine_fns(s)
    rt = {n: fns.get(n, (0, ''))[1] for n in ('vsf_CineBegin', 'vsf_CineEnd', 'vsf_CineRestore', 'vsf_SayFrom')}
    need = [('vsf_CineBegin', 'libNtve_gf_CinematicMode(true', 'letterbox and input off (cinematic mode)'), ('vsf_CineBegin', 'libNtve_gf_GlobalCinematicSetting(true', 'AI time and mission time paused'),
            ('vsf_CineBegin', 'vsf_TimersPause(true', 'countdowns paused'), ('vsf_CineRestore', 'libNtve_gf_CinematicMode(false', 'cinematic mode off'),
            ('vsf_CineRestore', 'libNtve_gf_GlobalCinematicSetting(false', 'AI and mission time resumed'), ('vsf_CineRestore', 'libNtve_gf_RestoreUnitSelection', 'selection restored'),
            ('vsf_CineEnd', 'TransmissionClearAll', 'lines cleared on skip'), ('vsf_CineEnd', 'UnitRemove', 'temporary units removed'),
            ('vsf_SayFrom', 'libNtve_gf_CinematicPortrait', 'talking-head portrait'), ('vsf_SayFrom', 'Wait(duration + 0.5, c_timeReal)', 'lines wait for each other')]
    miss = [why for fn, pat, why in need if pat not in rt[fn]]
    if miss: out.append(F('runtime cinematic/transmission frame incomplete: ' + ', '.join(miss)))
    for k, b in cines.items():
        first = [l.strip() for l in b.split('\n') if l.strip() and not re.match(r'unit \w+;$', l.strip())]
        if not first or not first[0].startswith('TriggerSkippableBegin'):
            out.append(F('cinematic %s is not skippable (its trigger must start with TriggerSkippableBegin)' % k))
        pf = fns.get('vsf_PlayCinematic_' + k, (0, ''))[1]
        if not re.search(r'vsf_CineBegin.*TriggerExecute\(vsf_trigCine_%s.*vsf_CineEnd.*vsf_CineFinal_%s.*vsf_CineRestore' % (k, k), pf, re.S):
            out.append(F('cinematic %s is not played inside Begin -> body -> End -> final state -> Restore (skip would leave the game in cinematic mode)' % k))
    ms = fns.get('vsf_MissionStart', (0, ''))[1]
    # Reachability: MissionStart must be called from the difficulty-pick/init path,
    # and spoiler suppression must not be on by default in the normal mission -
    # otherwise cinematics exist in the script but never show in game.
    callers = [n for n, (_, b) in fns.items() if n != 'vsf_MissionStart' and 'vsf_MissionStart();' in b]
    if not callers: out.append(F('vsf_MissionStart is never called: intro cinematic, objectives and mission logic exist but never run in game'))
    if re.search(r'bool vsf_spoilerSuppress\s*=\s*true', s): out.append(F('spoiler suppression defaults on in the normal mission: cinematics, portraits and voices are suppressed outside a test run'))
    fp = fns.get('vsf_FinishPick', (0, ''))[1]
    if 'vsf_MissionStart();' not in fp:
        out.append(F('vsf_FinishPick does not call vsf_MissionStart() synchronously: deferring the mission start into a separately created trigger thread made the intro cinematic and objectives vanish in game; call it directly (once-guarded) so the start chain is reachable in order'))
    _ms = fns.get('vsf_MissionStart', (0, ''))[1]
    _obj, _cine = _ms.find('ObjectiveCreate'), _ms.find('vsf_PlayCinematic_')
    if _obj >= 0 and _cine >= 0 and _obj > _cine:
        out.append(F('objectives are created after the intro cinematic in vsf_MissionStart: if the cinematic stalls or never ends, the mission has no objectives; create/register/arm objectives before playing the cinematic'))
    for k, b in cines.items():
        if 'TriggerSkippableEnd();' not in b: out.append(F('cinematic %s never calls TriggerSkippableEnd after completion: the skippable section stays open and can swallow later trigger actions' % k))
    intro = re.search(r'vsf_PlayCinematic_(\w+)\(\)', ms); obj = ms.find('ObjectiveCreate')
    if not intro: out.append(F('no intro cinematic: vsf_MissionStart plays no MapProject.cinematic (Blizzard: 49 of 49 missions open with one; a wall of lines at the start is Brood War style)'))
    else:
        k = intro.group(1); b = cines.get(k, '')
        sh, ln, ac = len(re.findall(r'\bvsf_Shot\(', b)), len(re.findall(r'\bvsf_SayCine\(', b)), len(re.findall(r'\bvsf_CineActor\(|\bvsf_CineTempUnit\(|\bvsf_CineAnim\(', b))
        for cm in c.manifest.get('cinematics', []):
            from sc2forge.mission import stray_cuts
            for why in stray_cuts(cm.get('shot_list') or []): out.append(F('cinematic %s: %s' % (cm.get('key'), why)))
        min_actions = 8  # show, don't tell, dynamically: camera moves between shots, units move/attack, effects act
        if sh < 3 or ln < 1 or ac < min_actions: out.append(F('intro cinematic %s is too static: %d camera shots (need 3 moving shots), %d lines (need 1), %d scripted actions (need %d: dynamic camera movement, unit movement/attacks and visible effects - shell launch/impact, warp, weapons - show, do not only talk, MIS-STORY-03)' % (k, sh, ln, ac, min_actions)))
        else: out.append(P('intro cinematic %s: %d shots, %d lines, %d scripted actions, skippable, cleaned up' % (k, sh, ln, ac)))
    loose = len(re.findall(r'\bvsf_Say\(', ms))
    if loose > 3: out.append(F('%d voiced lines at mission start outside the intro cinematic: a Brood War briefing wall; put the setup in the intro and spread the rest over reactions' % loose))
    inm = sum(len(re.findall(r'\bvsf_Say\(', b)) for n, (_, b) in fns.items() if n != 'vsf_MissionStart' and not n.startswith('vsf_Cine') and n != 'vsf_Say')
    if inm < 3: out.append(F('only %d in-mission transmission lines after the opening; Blizzard missions react to play with about 20 queued exchanges (need at least 3 lines)' % inm))
    logic = s.split('// Mission logic')[-1] if '// Mission logic' in s else s
    if re.search(r'UIDisplayMessage\([^;]*c_messageAreaChat', logic) or re.search(r'UIDisplayMessage\([^;]*StringToText\("[^"]{2,30}:\s', logic):
        out.append(F('character speech shown as text messages (Brood War style); use voiced portrait transmissions'))
    if re.search(r'\bSoundPlay\w*\([^;]*SoundLink\("VSF_', logic): out.append(F('voice lines played as plain sounds (no portrait, no subtitle); use MapProject.say'))
    vic = [(n, b) for n, (_, b) in fns.items() if re.search(r'GameOver\(1,\s*c_gameOverVictory', b)]
    if not vic: out.append(F('no victory (GameOver victory) found, so no outro can be checked'))
    for n, b in vic:
        g = re.search(r'GameOver\(1,\s*c_gameOverVictory', b).start(); o = [m for m in re.finditer(r'vsf_PlayCinematic_(\w+)\(\)', b) if m.start() < g]
        if not o: out.append(F('%s ends the mission without an outro cinematic or cinematic victory beat (Blizzard: 47 of 49 missions)' % n))
    return out or [P('story delivered the SC2 way')]

_MECH = {'enemy drops': ('drop', 'hercules', 'medivac', 'dropship', 'warp prism drop', 'overlord drop', 'nydus'),
         'area field': ('area field', 'ward', 'aura zone', 'area buff'), 'timed hold': ('hold', 'survive', 'countdown hold'),
         'escort': ('escort', 'convoy'), 'side quest': ('side quest', 'bonus objective'), 'hero revive': ('revive',),
         'base destruction': ('destroy base', 'base destruction'), 'collect': ('collect', 'gather relics', 'samples')}
def _mech_family(name):
    n = name.strip().lower()
    for fam, keys in _MECH.items():
        if n == fam or any(k in n for k in keys): return fam
    return n
def _script_mechanics(script):
    s = _code_only(script); fam = set()
    if re.search(r'\bvsf_Drop\(', s.split('// Mission logic')[-1] if '// Mission logic' in s else s): fam.add('enemy drops')
    if re.search(r'\bvsf_AreaBuffStart\(|vsf_AreaBuff_\w+\(', s.split('// Mission logic')[-1] if '// Mission logic' in s else s): fam.add('area field')
    return fam
def _brief_multi(c, key):
    t = c.text('Design_Brief.md') or ''
    return [m.group(1).strip() for m in re.finditer(r'^%s:\s*(.*)$' % key, t, re.M)]

@check('mechanic_variety', ['MIS-VAR-03'], 'static', scope='delivery', kinds=('mission',))
def mechanic_variety(c):
    """A mission must not reuse a signature mechanic of the previous chapter (The Molt repeated the Hercules drops of
    Kessel's Rest). Hercules and Medivac drops are one family ('enemy drops')."""
    b = c.brief()
    if b is None: return [F('no Design_Brief.md beside the map')]
    out = []; sig = b.get('SIGNATURE_MECHANICS', '')
    if not sig: return [F('brief lacks SIGNATURE_MECHANICS: (the mechanics that define this mission, comma separated)')]
    mine = {_mech_family(x) for x in sig.split(',') if x.strip() and x.strip().lower() != 'none'}
    used = _script_mechanics(c.script); und = used - mine
    if und: out.append(F('the map uses %s but SIGNATURE_MECHANICS does not declare it' % ', '.join(sorted(und))))
    prev = b.get('PREVIOUS_MISSION_BRIEF', '')
    if not prev: return out + [F('brief lacks PREVIOUS_MISSION_BRIEF: (repo-relative path of the previous chapter\'s Design_Brief.md, or "none (first chapter)")')]
    if prev.lower().startswith('none'): return out or [P('first chapter; signature mechanics: %s' % ', '.join(sorted(mine)))]
    pp = prev if os.path.isabs(prev) else os.path.join(ROOT, prev)
    if not os.path.exists(pp): pp = os.path.join(c.dir, prev)
    if not os.path.exists(pp): return out + [F('PREVIOUS_MISSION_BRIEF %s not found' % prev)]
    pt = open(pp, encoding='utf-8').read(); m = re.search(r'^SIGNATURE_MECHANICS:\s*(.*)$', pt, re.M)
    pm = {_mech_family(x) for x in (m.group(1).split(',') if m else []) if x.strip() and x.strip().lower() != 'none'}
    pmap = b.get('PREVIOUS_MISSION_MAP', '')
    if pmap:
        mp = pmap if os.path.isabs(pmap) else os.path.join(ROOT, pmap)
        if os.path.exists(mp):
            try: pm |= _script_mechanics(reader.read_map(mp).files.get('MapScript.galaxy', b'').decode('utf-8', 'replace'))
            except Exception as e: out.append(W('previous map unreadable: %s' % e))
    allowed = {}
    for r in _brief_multi(c, 'MECHANIC_REPEAT'):
        parts = [p.strip() for p in r.split('::')]
        if len(parts) == 2 and len(parts[1]) >= 40: allowed[_mech_family(parts[0])] = parts[1]
    rep = (mine | used) & pm
    for f in sorted(rep):
        if f in allowed: out.append(W('repeats "%s" from the previous chapter, justified: %s' % (f, allowed[f][:80])))
        else: out.append(F('repeats the previous chapter\'s signature mechanic "%s"; pick another mechanic or give MECHANIC_REPEAT: %s :: <story reason, 40+ characters>' % (f, f)))
    return out or [P('no signature mechanic of the previous chapter repeated (this: %s; previous: %s)' % (', '.join(sorted(mine)), ', '.join(sorted(pm)) or '-'))]

@check('ai_plan', ['MIS-AI-03'], 'static', scope='delivery', kinds=('mission',))
def ai_plan(c):
    """Every computer player has a deliberate AI decision in the brief (AI_PLAN: P<n> :: expand|rebuild|static|static_waves
    :: reason) and the map matches it: expand needs a computer AI and a free expansion nearer to it than to the player;
    rebuild needs a computer AI; static and static_waves need a scripted player (no melee AI, which builds and expands on
    its own), static_waves also scripted waves or drops."""
    if c.brief() is None: return [F('no Design_Brief.md beside the map')]
    plans = {}
    out = []
    for r in _brief_multi(c, 'AI_PLAN'):
        parts = [p.strip() for p in r.split('::')]
        m = re.match(r'P(\d+)$', parts[0]) if parts else None
        if len(parts) != 3 or not m or parts[1] not in ('expand', 'rebuild', 'static', 'static_waves') or len(parts[2]) < 25:
            out.append(F('AI_PLAN line "%s" must read P<n> :: expand|rebuild|static|static_waves :: <story and gameplay reason, 25+ characters>' % r[:60])); continue
        plans[int(m.group(1))] = parts[1]
    players = c.manifest.get('players') or []
    human = [p for p in players if p.get('control') == 'user']
    s = _code_only(c.script); bases = c.manifest.get('bases') or []
    for p in players:
        ctl = 'scripted' if p.get('scripted') else p.get('control')
        if ctl not in ('computer', 'scripted'): continue
        pid = p['id']
        if re.match(r'(?i)^(a\.?i\.?|computer|player)\s*\d*(\s*\(.*\))?$', (p.get('name') or '').strip()):
            out.append(F('P%d is named %r: computer players carry a fitting faction/story name '
                         '(difficulty is shown separately), never a default A.I. name' % (pid, p.get('name'))))
        gs = _strings(c, 'GameStrings.txt')
        if gs.get('MapInfo/Player%02d/Name' % pid) != p.get('name'):
            out.append(F('P%d map-data name %r does not match the declared name %r: GameStrings '
                         'MapInfo/Player%02d/Name is what the game shows' % (pid, gs.get('MapInfo/Player%02d/Name' % pid), p.get('name'), pid)))
        if ctl == 'computer' and p.get('ai', 'melee') == 'melee' and 'PlayerSetDifficulty(' in s:
            out.append(F('P%d runs melee AI with PlayerSetDifficulty: the game renames the slot to the lobby '
                         'name "A.I. 1 (Easy)" and hides %r; use campaign AI for a named campaign opponent '
                         '(MIS-AI-03)' % (pid, p.get('name'))))
        p = dict(p, control=ctl); plan = plans.get(pid)
        if plan is None: out.append(F('P%d (%s, %s) has no AI_PLAN line: decide expand / rebuild / static / static_waves and say why' % (pid, p.get('name'), p['control']))); continue
        if plan in ('expand', 'rebuild') and p['control'] != 'computer': out.append(F('P%d plans to %s but is a scripted player without AI' % (pid, plan)))
        if plan in ('static', 'static_waves') and p['control'] == 'computer': out.append(F('P%d plans to stay %s but runs the melee AI, which builds and expands on its own; make it MapProject.scripted' % (pid, plan)))
        budgeted = any(e[1] == pid for tl in (c.manifest.get('wave_budget') or {}).get('timelines', []) for v in tl['events'].values() for e in v)
        if plan == 'static_waves' and not budgeted and not re.search(r'\bvsf_(Wave|Drop|Push)\(\s*%d\b' % pid, s): out.append(F('P%d plans scripted waves but no vsf_Wave/vsf_Drop/vsf_Push for player %d exists' % (pid, pid)))
        if plan == 'expand':
            st = p.get('start'); hs = [h.get('start') for h in human if h.get('start')]
            free = [b for b in bases if b.get('owner') is None]
            near = [b for b in free if st and (not hs or math.hypot(b['hall'][0] - st[0], b['hall'][1] - st[1]) < min(math.hypot(b['hall'][0] - h[0], b['hall'][1] - h[1]) for h in hs))]
            if not near: out.append(F('P%d plans to expand but no free expansion lies nearer to it than to the player' % pid))
    return out or [P('AI plans: %s' % ', '.join('P%d %s' % kv for kv in sorted(plans.items())))]


# ================================================================ outline, edges, out-of-bounds, mineral backing (2026-12-09)
# docs/knowledge/sc2-map-edges.md, docs/knowledge/sc2-mineral-backing.md; GEN-EDGE-01..03, GEN-BASE-03

def _edge_grids(c):
    from sc2forge import edges as E
    g = E.cliff_grid(c.files.get('t3Terrain.xml', b'').decode('utf-8', 'replace'))
    return E, g

@check('playable_outline', ['GEN-EDGE-01'], 'static')
def playable_outline(c):
    E, g = _edge_grids(c)
    if g is None: return [F('t3Terrain.xml has no heightMap dimensions')]
    m = E.outline_metrics(g); v, why = E.outline_verdict(m, c.kind)
    return [(v, why)]

def _outer_cells(c, E, g):
    outer, inner = E.regions(g); oc = np.kron(outer, np.ones((2, 2), bool))
    return oc, np.kron(inner, np.ones((2, 2), bool))

def _oob_mask(c, Hc, Wc):
    """Cells outside the playable bounds (what the player sees beyond the map's usable area)."""
    L, B, R, T = [int(round(v)) for v in c.mi['playable']]
    m = np.ones((Hc, Wc), bool); m[B:T, L:R] = False
    return m

@check('oob_terrain', ['GEN-EDGE-02'], 'static')
def oob_terrain(c):
    """The area outside the playable bounds is terrain, not a flat stretched band: height varied or dressed with
    doodads (Blizzard ladder: height spread 1-5 and 1-5 doodads per 100 cells; flat and bare only on space/platform
    maps), every cell shows a real texture, border heights in range, and enough terrain between the playable bounds and
    the map edge (black void beyond the map otherwise)."""
    from sc2forge import edges as E
    out = []
    lv, hg = c.map.heightmap(); hg = np.asarray(hg, float); Hc, Wc = hg.shape[0] - 1, hg.shape[1] - 1
    oc = _oob_mask(c, Hc, Wc); ts = (c.manifest.get('tileset') or '')
    cellh = (hg[:-1, :-1] + hg[1:, :-1] + hg[:-1, 1:] + hg[1:, 1:]) / 4
    n = int(oc.sum())
    if n >= 200:
        hstd = float(cellh[oc].std())
        dd = sum(1 for d in c.doodads if 0 <= int(d['y']) < Hc and 0 <= int(d['x']) < Wc and oc[int(d['y']), int(d['x'])]) * 100.0 / n
        if (hstd < E.OOB_HSTD_MIN or dd < E.OOB_DOODADS_MIN) and not any(k in ts for k in E.SPACE_TILESETS):
            out.append(F('out-of-bounds area (%d cells) is empty scenery: height spread %.2f (need %.1f) and %.2f doodads per 100 cells (need %.1f), both required; the band outside the playable area and bare cliff rims are what the player sees beyond the map - dress them as scenery (MapProject.dress_edges with varied types/height), not a flat empty band (GEN-EDGE-02)' % (n, hstd, E.OOB_HSTD_MIN, dd, E.OOB_DOODADS_MIN)))
        else: out.append(P('out-of-bounds area dressed: height spread %.2f, %.2f doodads per 100 cells' % (hstd, dd)))
    tex = c.files.get('t3SyncTextureInfo', b'')
    if tex[:4] == b'RTXT' and c.manifest:          # our writer's layout: 8 texture names, then one slot per cell
        import struct
        _, W, H, _k = struct.unpack_from('<IIII', tex, 4); p = 20; names = []
        while len(names) < 8 and p < len(tex):
            e = tex.index(b'\0', p); names.append(tex[p:e].decode('latin-1')); p = e + 1
        top = np.frombuffer(tex[p:p + 8 * W * H], '<u4').reshape(H, W, 2)[:, :, 0] if len(tex) >= p + 8 * W * H else None
        bad = [i for i, nm in enumerate(names) if not nm.strip()]
        if top is not None:
            ob = (top >= len(names)) | np.isin(top, bad)
            if ob.any(): out.append(F('%d cells show an empty or missing texture slot (unpainted, renders black), rows %s' % (int(ob.sum()), sorted(set(np.nonzero(ob)[0].tolist()))[:6])))
    L, B, R, T = c.mi['playable']
    if B < 4 or Wc - R < 4 or L < 4 or Hc - T < 8: out.append(F('playable bounds %s leave less than 4 cells (8 at the top) to the map edge; the camera shows the void beyond the map (Blizzard minimum 4 bottom, 8 sides and top)' % (c.mi['playable'],)))
    return out or [P('out-of-bounds terrain ok')]

@check('edge_doodads', ['GEN-EDGE-03'], 'static')
def edge_doodads(c):
    """No clumps of large doodads outside Blizzard's edge sets glued to the playable wall, and varied out-of-bounds
    dressing. Wall band = walkable cells within 3 cells of the unpathable region that touches the map border."""
    from sc2forge import edges as E, lanes
    from sc2forge.mission import doodad_size
    from scipy import ndimage as ndi
    out = []
    lv, hg = c.map.heightmap(); lv = np.asarray(lv, int); Hc, Wc = lv.shape[0] - 1, lv.shape[1] - 1
    walk = lanes.walk_cells(lv, hg, [], c.mi['playable'], pnp=c.pnp())
    lab, _ = ndi.label(~walk); border = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
    outer = np.isin(lab, list(border)); dist = ndi.distance_transform_edt(~outer)
    def cell(d): return (int(d['y']), int(d['x'])) if 0 <= int(d['y']) < Hc and 0 <= int(d['x']) < Wc else None
    wall = [d for d in c.doodads if cell(d) and dist[cell(d)] <= E.EDGE_BAND and doodad_size(d['type']) == 'large' and not E.is_edge_type(d['type']) and not E.is_wall_piece(d['type'])]
    seen = set(); clumps = []
    for i in range(len(wall)):
        if i in seen: continue
        grp = [i]; seen.add(i); k = 0
        while k < len(grp):
            a = wall[grp[k]]
            for j, e in enumerate(wall):
                if j not in seen and math.hypot(a['x'] - e['x'], a['y'] - e['y']) <= E.CLUMP_LINK: seen.add(j); grp.append(j)
            k += 1
        if len(grp) > E.CLUMP_MAX: clumps.append(grp)
    if clumps:
        c0 = [wall[i] for i in clumps[0]]
        out.append(F('%d clumps of large non-edge doodads hug the playable wall, e.g. %d x %s at %.0f,%.0f; Blizzard dresses walls with edge-set pieces (data/edge_doodads.json) and keeps big set pieces off the rim' % (len(clumps), len(c0), sorted({d['type'] for d in c0})[:3], c0[0]['x'], c0[0]['y'])))
    oc = _oob_mask(c, Hc, Wc)
    edge = [d for d in c.doodads if cell(d) and oc[cell(d)] and not E.is_wall_piece(d['type'])]
    if len(edge) >= 15:
        cnt = collections.Counter(d['type'] for d in edge); top = cnt.most_common(1)[0]
        if len(cnt) < E.EDGE_TYPES_MIN or top[1] / len(edge) > E.EDGE_TOP_SHARE:
            out.append(F('out-of-bounds dressing is monotonous: %d doodads, %d types, %s is %.0f %% (need %d+ types, at most %.0f %% each)' % (len(edge), len(cnt), top[0], 100 * top[1] / len(edge), E.EDGE_TYPES_MIN, 100 * E.EDGE_TOP_SHARE)))
    return out or [P('no wall clumps of large non-edge doodads; %d out-of-bounds doodads, %d types' % (len(edge), len({d['type'] for d in edge})))]

@check('mineral_backing', ['GEN-BASE-03'], 'static')
def mineral_backing(c):
    """Mineral lines have their back against a cliff, chasm, water or other unpathable terrain (Blizzard campaign:
    median 100 % of a line's fields backed, 91 % of bases at least half; ladder pool 53 % of bases)."""
    from sc2forge import edges as E, lanes
    lv, hg = c.map.heightmap(); lv = np.asarray(lv, int)
    walk = lanes.walk_cells(lv, hg, [], c.mi['playable'], pnp=c.pnp())
    res = [dict(type=u['type'], x=u['x'], y=u['y'], amount=u['el'].get('Resources')) for u in c.res]
    halls = [(u['x'], u['y']) for u in c.units if u['type'] in TOWNHALLS] + [(o['x'], o['y']) for o in c.objs if o['tag'] == 'ObjectPoint' and o['type'] == 'StartLoc']
    bs = E.backing(res, halls, ~walk)
    if not bs: return [W('no mineral lines found')]
    good = sum(1 for b in bs if b['backed'] >= 0.5) / len(bs); out = []
    if c.kind == 'mission':
        mains = set()
        for p in c.manifest.get('players') or []:
            if p.get('start') and p.get('control') in ('user', 'computer'):
                b = min(bs, key=lambda b: math.hypot(b['x'] - p['start'][0], b['y'] - p['start'][1]))
                if math.hypot(b['x'] - p['start'][0], b['y'] - p['start'][1]) < 14: mains.add((b['x'], b['y'], b['backed'], p['id']))
        for (x, y, v, pid) in mains:
            if v < E.BACK_MIS_MAIN: out.append(F('P%d main mineral line at %.0f,%.0f lies in open ground: %.0f %% of its fields have unpathable terrain behind them (need %.0f %%)' % (pid, x, y, 100 * v, 100 * E.BACK_MIS_MAIN)))
        if good < E.BACK_MIS_SHARE: out.append(F('only %.0f %% of mineral lines have their back against cliffs/chasms (need %.0f %%; Blizzard campaign 91 %%): %s' % (100 * good, 100 * E.BACK_MIS_SHARE, [b['backed'] for b in bs])))
    elif good == 0: out.append(F('no mineral line on this ladder map has unpathable terrain behind it (every measured pool map has some; pool average 53 %% of bases)'))
    elif good < E.BACK_LAD_SHARE: out.append(W('only %.0f %% of mineral lines are backed by unpathable terrain (pool average 53 %%, 7 of 25 pool maps below %.0f %%)' % (100 * good, 100 * E.BACK_LAD_SHARE)))
    return out or [P('mineral lines backed: %s' % [b['backed'] for b in bs])]


# ================================================================ timer guards (2026-12-09)
_TIMER_READS = ('TimerGetRemaining', 'TimerGetElapsed', 'TimerGetDuration', 'TimerGetPeriod', 'TimerPause')

@check('timer_guards', ['MIS-TIMER-02'], 'static', kinds=('mission',))
def timer_guards(c):
    """A timer read on a timer variable that may still be null raises 'Could not get timer from parameter' (The Molt:
    vsf_OnWatch polled the countdown before it was started). Every TimerGetRemaining/Elapsed/Duration/Period and
    TimerPause needs a null guard on the same timer expression earlier in the same function (== null or != null), or
    the timer must be created or fired there (TimerCreate assignment, EventTimer(), TimerLastCreated()). Use
    vsf_TimerLeft(t), vsf_TimerElapsed(t) or vsf_CountdownLeft(i), which return -1.0 for a null timer."""
    s = _code_only(c.script); out = []; n = 0
    starts = list(re.finditer(r'^(?:bool|void|int|fixed|unit|point|text|string|timer|trigger|unitgroup|playergroup|region|color)\s+(\w+)\s*\([^)]*\)\s*\{', s, re.M))
    chunks = [(m.group(1), s[m.end() - 1:(starts[i + 1].start() if i + 1 < len(starts) else len(s))]) for i, m in enumerate(starts)]
    for fn, body in chunks:
        for m in re.finditer(r'\b(%s)\s*\(\s*([^,()]*(?:\[[^\]]*\])?[^,()]*?)\s*[,)]' % '|'.join(_TIMER_READS), body):
            arg = m.group(2).strip(); n += 1
            if re.match(r'(EventTimer|TimerLastCreated|TimerLastStarted)\s*\(', arg) or not arg: continue
            before = body[:m.start()]; a = re.escape(arg)
            if re.search(r'%s\s*[!=]=\s*null|null\s*[!=]=\s*%s' % (a, a), before): continue
            if re.search(r'%s\s*=\s*TimerCreate\s*\(' % a, before): continue
            if re.search(r'\bif\s*\(\s*%s\s*\)' % a, before): continue
            out.append(F('%s: %s(%s) has no null guard; a timer that was never created raises a script error. Use vsf_TimerLeft/vsf_CountdownLeft or test "%s != null" first' % (fn, m.group(1), arg, arg)))
    return out or [P('%d timer reads, all guarded against a null timer' % n)]

# unit data, start setup and dependency checks live in checks_units.py (registered into REGISTRY on import)
@check('stealth_rules', ['MIS-ALARM-01', 'MIS-ALARM-02'], 'static', kinds=('mission',))
def stealth_rules(c):
    """Alarm network fairness (sc2forge.stealth, MapProject.alarm_net): consequence stated, handler defined and
    announcing each alarm with a line or ping plus a live counter update, every sensor radius shown by a range ring of
    the same radius, Sensor Tower clones without the stock radar ring, watchers with the Calling countdown in the
    runtime. Maps without an alarm network pass."""
    al = c.manifest.get('alarm')
    if not al: return [P('no alarm network declared')]
    out = []; s = c.script; meta = c.manifest.get('custom') or []
    if len((al.get('consequence') or '').split()) < 6: out.append(F('alarm network without an announced consequence in words (MIS-ALARM-02)'))
    h = al.get('on_alarm') or ''
    m = re.search(r'bool\s+%s\s*\([^)]*\)\s*\{(.*?)\n\}' % re.escape(h), s, re.S) if h else None
    if not m: out.append(F('alarm handler %r is not defined in the script' % h))
    else:
        body = m.group(1)
        if 'vsf_CounterSet(' not in body: out.append(F('alarm handler %s never updates a live counter (MIS-ALARM-01)' % h))
        if 'vsf_Say(' not in body and 'vsf_Ping(' not in body and 'PingCreate(' not in body: out.append(F('alarm handler %s does not announce the alarm (line or ping)' % h))
    if 'Calling... ' not in s: out.append(F('watchers show no Calling countdown (stealth runtime missing)'))
    # Hollin Reach v1: alarms fired on plain range through cave walls and on transformed Changelings
    seen = re.search(r'unit vsf_AlarmSeen \(int i\) \{(.*?)\n\}', s, re.S)
    sb = seen.group(1) if seen else ''
    if 'vsf_AlarmLos(' not in sb: out.append(F('alarm sensors see by plain range: vsf_AlarmSeen has no terrain line-of-sight test (walls do not block)'))
    if 'vsf_AlarmDisguised(' not in sb: out.append(F('alarm sensors see Changelings in disguise: vsf_AlarmSeen has no Changeling filter'))
    rings = {round(float(x['radius']), 2) for x in meta if x.get('kind') == 'range_ring'}
    for r in al.get('radii') or []:
        if round(float(r), 2) not in rings: out.append(F('sensor radius %.1f has no range ring of the same radius: the visible circle would not tell the truth' % r))
    for u in meta:
        if u.get('kind') == 'unit' and u.get('parent') == 'SensorTower' and 'SensorTowerRadar' not in (u.get('removed_behaviors') or []):
            out.append(F('%s is a Sensor Tower clone that keeps SensorTowerRadar (shows the stock 22-30 ring)' % u['id']))
    return out or [P('alarm network: %d sensors, %d watchers, %d detectors; consequence stated, handler announces and counts, rings match radii %s' % (
        al.get('sensors', 0), al.get('watchers', 0), al.get('detectors', 0), al.get('radii')))]

import checks_units  # noqa: E402,F401
import checks_hero  # noqa: E402,F401
import checks_place  # noqa: E402,F401
import checks_tech  # noqa: E402,F401
import checks_safety  # noqa: E402,F401
import checks_waves  # noqa: E402,F401
import checks_coherence  # noqa: E402,F401
import checks_ai  # noqa: E402,F401
import checks_ai_lessons  # noqa: E402,F401
import checks_ai_expansion  # noqa: E402,F401
import checks_ai_liveness  # noqa: E402,F401
import checks_ai_research  # noqa: E402,F401
import checks_visual_preservation  # noqa: E402,F401
checks_visual_preservation.register()
import checks_morph_attachments  # noqa: E402,F401
checks_morph_attachments.register()
import checks_loading  # noqa: E402,F401
import checks_attack_sound  # noqa: E402,F401
import checks_unit_content  # noqa: E402,F401
import checks_display_morph  # noqa: E402,F401
import checks_morph_unlocks  # noqa: E402,F401
import checks_upgrade_icons  # noqa: E402,F401

@check('attack_sounds', ['GEN-SOUND-01'], 'static')
def attack_sounds(c):
    """GEN-SOUND-01: every custom weapon resolves a launch/swing sound and an impact sound, or inherits stock wiring
    unchanged, or has an ATTACK_SOUND_OK note; silent typos, missing actors and model-event-only sounds without a note FAIL.
    Static only."""
    return checks_attack_sound.check_map(c)


@check('upgrade_icons', ['GEN-UPGRADE-01'], 'static')
def upgrade_icons(c):
    """GEN-UPGRADE-01: weapon and armor info icons of custom units match an upgrade line and change with each level, and
    the attack/armor upgrades of that line raise the custom weapon damage and the unit armor (burrowed forms included),
    unless a UPGRADE_ICON_OK note gives a specific reason. Static only."""
    return checks_upgrade_icons.check_map(c)


import checks_unittest_display  # noqa: E402,F401


@check('unittest_display', ['GEN-TEST-09'], 'static')
def unittest_display(c):
    """GEN-TEST-09: unit test maps show a compact result list and a summary in separate, non-overlapping areas."""
    return checks_unittest_display.check_map(c)

import checks_unittest_parallel  # noqa: E402,F401


@check('unittest_parallel', ['GEN-TEST-10'], 'static')
def unittest_parallel(c):
    """GEN-TEST-10: unit test maps run independent checks in parallel isolated cells (up to 6) with cell-scoped regions."""
    return checks_unittest_parallel.check_map(c)

import checks_command_cards  # noqa: E402,F401


@check('command_card_layout', ['GEN-UI-02', 'GEN-UI-03', 'GEN-UI-04'], 'static')
def command_card_layout(c):
    """GEN-UI-02: every player's visible command card is compact and no two visible buttons share a slot."""
    return checks_command_cards.check_map(c)

import checks_missiles  # noqa: E402,F401


@check('missile_data', ['GEN-MISSILE-01'], 'static')
def missile_data(c):
    """GEN-MISSILE-01: custom projectiles resolve their missile actor, model, launch unit and attack action."""
    return checks_missiles.check_map(c)

import checks_ability_requirements  # noqa: E402,F401
import checks_ability_commands  # noqa: E402,F401


@check('inherited_ability_requirements', ['GEN-CLONE-01'], 'static')
def inherited_ability_requirements(c):
    '''GEN-CLONE-01: cloned abilities are reviewed for inherited requirements tied to the original caster.'''
    return checks_ability_requirements.check_map(c)

@check('ability_command_indices', ['GEN-MOD-16'], 'static')
def ability_command_indices(c):
    """GEN-MOD-16: ability command indices match the command list and the order target."""
    return checks_ability_commands.check_map(c)

import checks_custom_assets  # noqa: E402,F401


@check('custom_unit_assets', ['GEN-ASSET-01'], 'static', kinds=('mission', 'ladder', 'mod'))
def custom_unit_assets(c):
    """GEN-ASSET-01: every custom unit or building has its own button icon, wireframe, group icon, portrait, responses,
    death sound and strings (buildings also placement model, construction model and footprint), unless a
    CUSTOM_ASSET_OK note gives a specific reason. Static only."""
    return checks_custom_assets.check_map(c)

import checks_attachment_return  # noqa: E402,F401


@check('attach_methods', ['GEN-COMPOSE-12'], 'static')
def attach_methods(c):
    """GEN-COMPOSE-12: attach queries name defined attach methods or existing model attachment points."""
    return checks_attachment_return.check_map(c, checks_attachment_return.R_ATTACH)


@check('morph_return_buttons', ['GEN-MORPH-06'], 'static')
def morph_return_buttons(c):
    """GEN-MORPH-06: reversible morph and burrow forms have one working return button and rebind inherited buttons."""
    return checks_attachment_return.check_map(c, checks_attachment_return.R_RETURN)


@check('attached_parts_on_mesh', ['GEN-COMPOSE-13'], 'static')
def attached_parts_on_mesh(c):
    """GEN-COMPOSE-13: attached visual parts sit on the host body mesh."""
    return checks_attachment_return.check_map(c, checks_attachment_return.R_MESH)


import checks_unit_models  # noqa: E402,F401


@check('imported_unit_models', ['GEN-PORTRAIT-01', 'GEN-MODEL-BURROW-01', 'GEN-MODEL-SYMMETRY-01'], 'static', kinds=('mission', 'ladder', 'mod'))
def imported_unit_models(c):
    '''Imported unit and building models pass the unit-model animation checks.'''
    return checks_unit_models.check_map(c)

import checks_producible  # noqa: E402,F401


@check('unit_producible', ['GEN-PROD-01'], 'static', kinds=('mission', 'ladder', 'mod'))
def unit_producible(c):
    """GEN-PROD-01: custom units and buildings are produced through producer command cards; replaced stock units are not producible."""
    return checks_producible.check_map(c)

import checks_selfcontained  # noqa: E402,F401


@check('selfcontained_delivery', ['GEN-PKG-01'], 'structural')
def selfcontained_delivery(c):
    """GEN-PKG-01: a delivered map depends only on Blizzard data and embeds all custom mod content."""
    return checks_selfcontained.check_map(c)


import checks_range_indicators  # noqa: E402,F401


@check('range_indicators', ['GEN-RANGE-01'], 'static', kinds=('mission', 'ladder', 'mod'))
def range_indicators(c):
    '''GEN-RANGE-01: range indicators are temporary, visible only to permitted players and not on the minimap unless documented.'''
    return checks_range_indicators.check_map(c)
import checks_mission_opening  # noqa: E402,F401
import checks_asset_reuse  # noqa: E402,F401
import checks_fog  # noqa: E402,F401
import checks_planning  # noqa: E402,F401
import checks_visual_gates  # noqa: E402,F401
