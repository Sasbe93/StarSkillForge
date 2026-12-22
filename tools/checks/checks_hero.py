"""No-base hero, infiltration and cave missions (registered into checks.REGISTRY; imported at the end of checks.py).

hero_mission_type, hero_outline, hero_corridors, hero_forces, hero_reveals, hero_stealth_cues, hero_doodads, hero_cave_share, hero_ramps
(MIS-HERO-01..09). Numbers: docs/knowledge/sc2-hero-missions.md (13 Blizzard no-base missions, derived numbers only).
They run only on missions whose brief declares `MISSION_TYPE: hero|infiltration|cave` (a `NO_BASE:` mission without it counts
as `hero` and fails hero_mission_type). FAIL = outside everything Blizzard shipped, WARN = outside its middle half."""
import re
import numpy as np
import checks as K
from checks import check, P, F, W
from sc2forge import heroshape as H, analysis as A

L = H.LIMITS
TYPES = ('hero', 'infiltration', 'cave', 'base')
CUE = re.compile(r'alarm|search\s*light|spot\s*light|security\s*cam|surveillance|siren|beacon_?light|camera', re.I)

def _type(c):
    """Declared hero-mission type: 'hero' | 'infiltration' | 'cave', or None for base missions and non-missions."""
    if c.kind != 'mission': return None
    b = c.brief() or {}; t = (b.get('MISSION_TYPE') or '').split('::')[0].strip().lower()
    if t in ('hero', 'infiltration', 'cave'): return t
    if 'NO_BASE' in b and t not in TYPES: return 'hero'
    if 'NO_BASE' in b and t == 'base': return 'hero'
    return None

def _skip(c): return [P('not a no-base hero/infiltration/cave mission (MISSION_TYPE %s)' % ((c.brief() or {}).get('MISSION_TYPE') or 'absent'))]

def _walk(c):
    lv, hg = c.map.heightmap(); w = A.walkable(lv, hg); Lb, B, R, T = [int(round(v)) for v in c.mi['playable']]
    pl = np.zeros(w.shape, bool); pl[B:T, Lb:R] = True; w = w & pl; pn = c.pnp()
    if pn is not None and pn.shape == w.shape: w = w & ~pn
    return w

@check('hero_mission_type', ['MIS-HERO-01'], 'static', kinds=('mission',))
def hero_mission_type(c):
    b = c.brief() or {}; t = (b.get('MISSION_TYPE') or '').split('::')[0].strip().lower(); nb = 'NO_BASE' in b
    if t and t not in TYPES: return [F('MISSION_TYPE "%s" is not one of hero | infiltration | cave | base' % t)]
    if nb and t in ('', 'base'): return [F('a NO_BASE mission must declare MISSION_TYPE: hero | infiltration | cave in the brief (it is judged against the Blizzard hero missions); got "%s"' % (t or 'none'))]
    if t in ('hero', 'infiltration', 'cave') and not nb: return [F('MISSION_TYPE %s needs the NO_BASE line with its reason (a hero mission has no base)' % t)]
    return [P('MISSION_TYPE %s' % (t or 'absent (base mission)'))]

@check('hero_outline', ['MIS-HERO-02'], 'static', kinds=('mission',))
def hero_outline(c):
    if not _type(c): return _skip(c)
    E, g = K._edge_grids(c)
    if g is None: return [F('t3Terrain.xml has no heightMap dimensions')]
    m = E.outline_metrics(g); s, f = m['straight'], m['fill_bbox']
    msg = 'outline %.0f %% straight runs, fills %.0f %% of its bounding box (Blizzard hero missions: straight median 11 %%, upper quartile 30 %%, max 48 %%; fill upper quartile 77 %%, max 96 %%)' % (100 * s, 100 * f)
    if s > L['straight_fail'] or f > L['fill_fail']: return [F(msg)]
    if s > L['straight_warn'] or f > L['fill_warn']: return [W(msg + '; above the Blizzard upper quartile (30 % straight, 85 % fill): make it more organic')]
    return [P(msg)]

def _shape(c):
    m = H.free_metrics(_walk(c)); return m

@check('hero_corridors', ['MIS-HERO-03'], 'static', kinds=('mission',))
def hero_corridors(c):
    t = _type(c)
    if not t: return _skip(c)
    m = _shape(c); out = []
    msg = 'corridor share (ground a 13-wide square does not fit) %.2f, within 4 cells of a wall %.2f (Blizzard hero missions: min .25 / .33, lower quartile .50 / .59)' % (m['corridor'], m['wall4'])
    if m['corridor'] < L['corridor_fail'] or m['wall4'] < L['wall4_fail']: out.append(F(msg + ': an open plateau, not a hero-mission map'))
    elif m['corridor'] < L['corridor_warn'] or m['wall4'] < L['wall4_warn']: out.append(W(msg + ': more open than three quarters of the Blizzard hero missions'))
    else: out.append(P(msg))
    return out

@check('hero_corridor_widths', ['MIS-HERO-13'], 'static', kinds=('mission',))
def hero_corridor_widths(c):
    """Corridors vary in width with chambers like Blizzard's no-base missions, measured with the same 2x2-block method
    on both sides (Hollin Reach v2: tunnels 4-6 wide for 42 cells at a stretch, 'one long narrow passage')."""
    if not _type(c): return _skip(c)
    m = H.width_metrics(_walk(c)); X = H.WIDTH; out = []
    if m is None: return [F('no walkable ground')]
    msg = ('widths p10 %.0f / median %.0f, share >= 8 wide %.2f, >= 12 %.2f, >= 16 %.2f, widest %.0f, CV %.2f, longest narrow run %d, '
           '%d chambers >= 12 wide (%.2f per 1000 cells)' % (m['p10'], m['p50'], m['ge8'], m['ge12'], m['ge16'], m['maxw'], m['cv'], m['longest_narrow'], m['chambers12'], m['chambers12_per_k']))
    if m['ge8'] < X['ge8_fail']: out.append(F('only %.0f %% of the corridor ridge is 8+ cells wide (Blizzard min 32 %%, caves 40-59 %%): widen the tunnels' % (100 * m['ge8'])))
    elif m['ge8'] < X['ge8_warn']: out.append(W('%.0f %% of the ridge 8+ wide, below the Blizzard caves (40-59 %%)' % (100 * m['ge8'])))
    if m['ge12'] < X['ge12_fail']: out.append(F('only %.0f %% of the ridge is 12+ wide (Blizzard min 7 %%): add chambers' % (100 * m['ge12'])))
    if m['maxw'] < X['maxw_fail']: out.append(F('the widest chamber is %.0f cells (Blizzard min 14.4)' % m['maxw']))
    if m['chambers12'] < X['ch12_min'] or m['chambers12_per_k'] < X['ch12_per_k']:
        out.append(F('%d chambers 12+ wide (%.2f per 1000 free cells; need >= %d and >= %.1f, Blizzard min about .85)' % (m['chambers12'], m['chambers12_per_k'], X['ch12_min'], X['ch12_per_k'])))
    if m['longest_narrow'] > X['narrow_fail']: out.append(F('a narrow (< 8 wide) passage runs %d cells (Blizzard max 42, median about 18): break it with a chamber' % m['longest_narrow']))
    elif m['longest_narrow'] > X['narrow_warn']: out.append(W('a narrow passage runs %d cells (Blizzard median about 18)' % m['longest_narrow']))
    if m['cv'] < X['cv_fail']: out.append(F('the corridor width barely varies (CV %.2f, Blizzard min .38): vary the width' % m['cv']))
    if m['ge16'] > X['ge16_fail']: out.append(F('%.0f %% of the ridge is 16+ wide: an open plateau (Blizzard max 34 %%)' % (100 * m['ge16'])))
    elif m['ge16'] > X['ge16_warn']: out.append(W('%.0f %% of the ridge is 16+ wide (Blizzard max 34 %%)' % (100 * m['ge16'])))
    return [(st, x + ' [' + msg + ']') for st, x in out] or [P(msg)]

@check('hero_ramps', ['MIS-HERO-09'], 'static', kinds=('mission',))
def hero_ramps(c):
    t = _type(c)
    if not t: return _skip(c)
    ws = H.ramp_widths(c.files.get('t3Terrain.xml', b'').decode('utf-8', 'replace'))
    if not ws: return [W('no ramps: a hero mission links its levels with ramps (Blizzard median 8, width w 1.4-2.8)')]
    med = float(np.median(ws)); lo, hi = L['cave_ramp_w'] if t == 'cave' else (0, L['ramp_w_max'])
    msg = 'median ramp width w=%.1f over %d ramps (Blizzard hero missions: median 2.8, at most 3.4; cave routes 4-6.3 cells = w 1.4-2.8)' % (med, len(ws))
    return [W(msg)] if (med > hi or med < lo) else [P(msg)]

@check('hero_cave_share', ['MIS-HERO-08'], 'static', kinds=('mission',))
def hero_cave_share(c):
    if _type(c) != 'cave': return [P('MISSION_TYPE is not cave (the cave share applies only to declared caves)')]
    m = _shape(c)
    if m['wall4'] < L['cave_wall4'] or m['corridor'] < L['cave_corridor']:
        return [F('declared cave, but only %.0f %% of the ground is within 4 cells of a wall and %.0f %% is corridor (cave missions need >= %.0f %% and >= %.0f %%: Blizzard caves 72-90 %% and 72-97 %%)' % (100 * m['wall4'], 100 * m['corridor'], 100 * L['cave_wall4'], 100 * L['cave_corridor']))]
    return [P('cave feel: %.0f %% near walls, %.0f %% corridor' % (100 * m['wall4'], 100 * m['corridor']))]

def _supplies(c):
    from checks import UNIT_SUPPLY
    try: cust = K.custom_catalog(c)[0].get('units', {})
    except Exception: cust = {}
    def base(t, d=0):
        el = cust.get(t); par = el.get('parent') if el is not None else None
        return base(par, d + 1) if par and d < 4 else t
    users = {str(p['id']) for p in c.manifest.get('players', []) if p.get('control') == 'user'}
    hostile = {str(p['id']) for p in c.manifest.get('players', []) if p.get('control') != 'user' and p.get('id') not in (0, 15, 16)}
    mine = sum(UNIT_SUPPLY.get(base(u['type']), 0) for u in c.units if u['player'] in users)
    them = sum(UNIT_SUPPLY.get(base(u['type']), 0) for u in c.units if u['player'] in hostile)
    return mine, them

@check('hero_forces', ['MIS-HERO-04'], 'static', kinds=('mission',))
def hero_forces(c):
    """Enemy-to-start supply ratio against the Blizzard hero missions. Since 2026-12-09 a WARN only: the FAIL moved to the
    per-encounter check hero_encounters (MIS-DIFF-04), which counts hero strength (Hollin Reach v2 passed the ratio and
    still played 'like impossible' on Easy)."""
    if not _type(c): return _skip(c)
    mine, them = _supplies(c)
    if mine <= 0: return [W('the player starts with no army supply on the map; the enemy-to-start ratio cannot be judged (enemy supply %.0f)' % them)]
    r = them / mine
    msg = 'enemy supply %.0f against %.0f start supply = ratio %.1f (Blizzard hero missions: min 9.2 apart from one tutorial, median about 28)' % (them, mine, r)
    if r < L['ratio_warn']: return [W(msg + '; few enemies for a hero mission (the encounters decide: hero_encounters)')]
    return [P(msg)]

DEF_VALUE = {'Bunker': 4, 'PhotonCannon': 2, 'SpineCrawler': 2, 'SporeCrawler': 0, 'MissileTurret': 0, 'PlanetaryFortress': 6,
             'SiegeTankSieged': 3, 'WidowMineBurrowed': 2, 'KerriganVoidCoopUnstoppable': 0}
LEVELS = ['easy', 'normal', 'hard', 'brutal']

def _forces(c):
    """Per-level hostile pre-placed units (tiers removed) and the player's hero-weighted start force."""
    from checks import UNIT_SUPPLY
    from sc2forge import encounters as EN
    try: cust = K.custom_catalog(c)[0].get('units', {})
    except Exception: cust = {}
    def base(t, d=0):
        el = cust.get(t); par = el.get('parent') if el is not None else None
        return base(par, d + 1) if par and d < 4 else t
    def sup(t):
        el = cust.get(t)
        if el is not None and not el.get('parent'):
            f = el.find('Food'); return abs(float(f.get('value'))) if f is not None else 0.0
        b = base(t)
        if b in ('SCV', 'Drone', 'Probe', 'MULE'): return 0.0        # workers are no encounter
        return UNIT_SUPPLY.get(b, DEF_VALUE.get(b, 0))
    def hero_value(t):
        el = cust.get(t)
        if el is None or el.find("Attributes[@index='Heroic']") is None: return None
        lm = el.find('LifeMax'); return float(lm.get('value')) / EN.HERO_LIFE_PER_SUPPLY if lm is not None else 2.0
    users = {str(p['id']) for p in c.manifest.get('players', []) if p.get('control') == 'user'}
    hostile = {str(p['id']) for p in c.manifest.get('players', []) if p.get('control') != 'user' and p.get('id') not in (0, 15, 16)}
    force = 0.0
    for u in c.units:
        if str(u['player']) in users:
            hv = hero_value(u['type']); force += hv if hv is not None else sup(u['type'])
    tiers = c.manifest.get('tiers') or {}
    rank = {k: i for i, k in enumerate(LEVELS)}
    host = [u for u in c.units if str(u['player']) in hostile and sup(u['type']) > 0]
    users_force = force
    per = {}
    for lv in LEVELS:
        gone = set()
        for k, ids in tiers.items():
            if rank.get(k, 0) > rank[lv]: gone |= {int(i) for i in ids}
        us = [u for u in host if int(u['id']) not in gone]
        encs = EN.clusters([(u['x'], u['y'], sup(u['type'])) for u in us])
        per[lv] = dict(total=sum(sup(u['type']) for u in us), largest=max([sum(e) for e in encs] or [0]), n=len(encs))
    return force, per, EN

@check('difficulty_easy', ['MIS-DIFF-03'], 'static', kinds=('mission',))
def difficulty_easy(c):
    """Easy is meaningfully easier, and the scaling reaches the pre-placed forces, not only scripted waves (Hollin Reach
    v2: scale 70 % touched only waves, pre-placed guards were almost the same on Easy; 'Easy plays like impossible').
    Easy pre-placed enemy supply at most 80 % of Normal (FAIL); the largest Easy encounter at most 80 % of Normal's (WARN);
    the script scale for Easy at most 80 (FAIL). Pre-placed units leave per level through manifest tiers (MapProject.tier)."""
    force, per, EN = _forces(c); out = []
    sc = (c.manifest.get('difficulty') or {}).get('scale') or {}
    if sc and sc.get('easy', 100) > 80: out.append(F('Easy scales scripted forces to %s %% (at most 80 %%)' % sc.get('easy')))
    e, n = per['easy'], per['normal']
    if n['total'] <= 0: return out or [P('no pre-placed hostile combat units')]
    msg = 'pre-placed enemy supply Easy %.0f / Normal %.0f (%.0f %%), largest encounter %.0f / %.0f' % (e['total'], n['total'], 100 * e['total'] / n['total'], e['largest'], n['largest'])
    if e['total'] > EN.EASY_SHARE_MAX * n['total']: out.append(F(msg + ': Easy must remove at least 20 % of the pre-placed enemy (MapProject.tier, encounters.easy_tier)'))
    elif e['largest'] > EN.EASY_SHARE_MAX * n['largest']: out.append(W(msg + ': the largest encounter is nearly as strong on Easy'))
    return out or [P(msg)]

@check('hero_encounters', ['MIS-DIFF-04'], 'static', kinds=('mission',))
def hero_encounters(c):
    """No-base missions: the largest single encounter (single-link cluster of pre-placed hostile combat units, 6 cells)
    against the player's start force, a hero counted by life (Queen 175 life = 2 supply). Easy: at most 1.0 x the force,
    Normal: at most 1.6 x (FAIL). Design limits, not Blizzard-derived (see docs/knowledge/sc2-hero-missions.md)."""
    if not _type(c): return _skip(c)
    force, per, EN = _forces(c); out = []
    if force <= 0: return [W('no player start force on the map')]
    for lv, lim in (('easy', EN.EASY_ENC_MAX), ('normal', EN.NORMAL_ENC_MAX)):
        big = per[lv]['largest']
        if big > lim * force: out.append(F('%s: the largest encounter is %.0f supply against a start force of %.1f (hero-weighted), %.1f x (at most %.1f x): split it or remove units on %s' % (lv, big, force, big / force, lim, lv)))
    return out or [P('largest encounter Easy %.0f / Normal %.0f against a hero-weighted start force of %.1f' % (per['easy']['largest'], per['normal']['largest'], force))]

@check('hero_reveals', ['MIS-HERO-05'], 'static', kinds=('mission',))
def hero_reveals(c):
    if not _type(c): return _skip(c)
    s = c.script; rev = len(re.findall(r'\b(?:VisRevealerCreate|VisRevealArea)\s*\(', s)); pg = len(re.findall(r'\b(?:PingCreate|vsf_Ping)\s*\(', s))
    msg = '%d vision-reveal and %d ping call sites in the script (Blizzard hero missions: at least 6 and 7)' % (rev, pg)
    if rev == 0 and pg == 0: return [F(msg + ': objectives are neither revealed nor pinged')]
    if rev < L['reveals_min'] or pg < L['pings_min']: return [W(msg + ': objectives should be shown by a vision reveal and a ping when they appear')]
    return [P(msg)]

@check('hero_stealth_cues', ['MIS-HERO-06'], 'static', kinds=('mission',))
def hero_stealth_cues(c):
    if not _type(c): return _skip(c)
    stealth = bool(c.manifest.get('alarm') or c.manifest.get('patrols'))
    if not stealth: return [P('no stealth mechanics (alarm network or patrols) declared')]
    n = sum(1 for o in c.objs if o['tag'] in ('ObjectUnit', 'ObjectDoodad') and CUE.search(o['type']))
    msg = '%d alarm-light, searchlight or camera props placed (Blizzard stealth missions place 6-60; sight rings alone do not count)' % n
    if n == 0: return [F(msg + ': the alarm range must be shown by props in the world, not only by a ring')]
    if n < L['cues_min']: return [W(msg)]
    return [P(msg)]

@check('hero_doodads', ['MIS-HERO-07'], 'static', kinds=('mission',))
def hero_doodads(c):
    if not _type(c): return _skip(c)
    n = len({d['type'] for d in c.doodads})
    msg = '%d doodad types (Blizzard hero missions: min 22, lower quartile 42)' % n
    if n < L['types_fail']: return [F(msg)]
    if n < L['types_warn']: return [W(msg + ': add landmarks and variety')]
    return [P(msg)]

# ------------------------------------------------------------------ cave air and start routes (MIS-HERO-11/12)
AIR = {'Overlord', 'OverlordTransport', 'Overseer', 'OverseerSiegeMode', 'Mutalisk', 'Corruptor', 'BroodLord', 'Viper', 'Scourge',
       'Medivac', 'VikingFighter', 'Banshee', 'Raven', 'Battlecruiser', 'Liberator', 'Hercules', 'Dropship', 'Wraith', 'Phoenix',
       'VoidRay', 'Oracle', 'Tempest', 'Carrier', 'Observer', 'WarpPrism', 'Mothership', 'Interceptor', 'LocustMPFlying'}
def _air_types(c):
    """Air unit types: the stock list plus custom units parented on one."""
    air = set(AIR)
    try:
        for u, el in K.custom_catalog(c)[0]['units'].items():
            if el.get('parent') in AIR: air.add(u)
    except Exception: pass
    return air

@check('hero_cave_air', ['MIS-HERO-11'], 'static', kinds=('mission',))
def hero_cave_air(c):
    """Caves and underground missions have no player air (Sasbe 2026-12-09, Hollin Reach v1 Overseer: an air unit reaches
    every spot of a cave map, so the cave layout means nothing) unless the brief declares where air paths are blocked:
    AIR_BLOCKERS: <where and how> :: <reason>. Enemy air (Ravens) only with the same line. Pre-placed and script-created
    units both count."""
    if _type(c) != 'cave' and not re.search(r'\bcave|underground|cavern', (c.brief() or {}).get('MISSION_TYPE', ''), re.I): return _skip(c)
    b = c.brief() or {}
    if len(b.get('AIR_BLOCKERS', '')) >= 30: return [P('air allowed: AIR_BLOCKERS declared (%s)' % b['AIR_BLOCKERS'][:60])]
    air = _air_types(c); out = []
    for u in c.units:
        if u['type'] in air and u['player'] is not None and int(u['player']) > 0:
            out.append(F('%s %s (player %s) in a cave mission: air reaches every spot; remove it or declare AIR_BLOCKERS' % (
                'player air' if int(u['player']) == 1 else 'enemy air', u['type'], u['player'])))
    for t in sorted(set(re.findall(r'UnitCreate\(\s*\d+\s*,\s*"(\w+)"', c.script)) & air):
        out.append(F('script creates the air unit %s in a cave mission' % t))
    return out or [P('no air units in the cave mission')]

@check('hero_start_routes', ['MIS-HERO-12'], 'static', kinds=('mission',))
def hero_start_routes(c):
    """A hero mission starts on one route (Sasbe 2026-12-09: two ways right at the start of Hollin Reach v1 felt pointless):
    walking out from the player start, the walkable ground between path distance 12 and 30 cells splits into at most
    one branch that leads on (a branch counts when it reaches path distance 45); more need START_ROUTES: <n> :: <reason>."""
    if not _type(c): return _skip(c)
    from scipy import ndimage as ndi
    import collections
    w = _walk(c); st = [(p['start'][0], p['start'][1]) for p in c.manifest.get('players', []) if p.get('control') == 'user' and p.get('start')]
    if not st: return [F('no user start in the manifest')]
    x0, y0 = int(st[0][0]), int(st[0][1])
    if not w[y0, x0]: return [F('the user start %d,%d is not on walkable ground' % (x0, y0))]
    H_, W_ = w.shape; dist = np.full(w.shape, -1, int); dist[y0, x0] = 0; q = collections.deque([(x0, y0)])
    while q:
        x, y = q.popleft()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = x + dx, y + dy
            if 0 <= nx < W_ and 0 <= ny < H_ and w[ny, nx] and dist[ny, nx] < 0: dist[ny, nx] = dist[y, x] + 1; q.append((nx, ny))
    band = (dist >= 12) & (dist <= 30)
    lab, n = ndi.label(band, structure=np.ones((3, 3)))
    far = (dist >= 45)
    leads = 0
    for k in range(1, n + 1):
        comp = lab == k
        # the branch leads on when cells beyond it (distance 31..45) touch it and connect to the far ground
        grown = ndi.binary_dilation(comp, iterations=2) & (dist > 30)
        if not grown.any(): continue
        lab2, _ = ndi.label((dist > 30) & w, structure=np.ones((3, 3)))
        ids = set(np.unique(lab2[grown])) - {0}
        if any((far & (lab2 == i)).any() for i in ids): leads += 1
    b = c.brief() or {}
    m = re.match(r'\s*(\d+)\s*::\s*(\S.{24,})', b.get('START_ROUTES', ''))
    allowed = int(m.group(1)) if m else 1
    msg = '%d branch(es) lead on from the start (path distance 12-30 cells)' % leads
    if leads > allowed: return [F(msg + ': a hero mission starts on one route; open branches later, or START_ROUTES: <n> :: <reason>')]
    return [P(msg)]
