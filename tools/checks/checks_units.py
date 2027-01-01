"""Unit data, start setup and dependency checks (registered into checks.REGISTRY; imported at the end of checks.py).

unit_actor_wiring, ability_slots_unique, scale_justified (GEN-CUSTOM-02..04), dependency_stack (GEN-DEPS-02),
start_forces (MIS-START-03), natural_grouping (MIS-PLACE-02), invulnerable_cue (MIS-INVULN-01).
Thresholds come from Blizzard data and maps (docs/knowledge/sc2-data-editor-units.md). Static only."""
import re, os, json, math, itertools, collections
import checks as K
from checks import check, P, F, W
from sc2forge import custom as CU

def _facts(): return CU.unit_facts()
def _cat(c): return K.custom_catalog(c)[0]
def _base(t, cat, d=0):
    el = cat['units'].get(t); par = el.get('parent') if el is not None else None
    return _base(par, cat, d + 1) if par and d < 6 else t

# ------------------------------------------------------------------ unit actors
@check('unit_actor_wiring', ['GEN-CUSTOM-02'], 'static')
def unit_actor_wiring(c):
    """Every custom unit gets its own working actor: the actor's inherited own-unit events (UnitBirth/UnitRevive/
    UnitConstruction.<stock unit>, from template tokens resolved on the stock actor) are re-pointed to the custom unit,
    so the actor is created for it and never for stock units (in game: 'Unable to create unit actor. Creating fallback
    sphere unit.' and 'More than one CActorUnit persisting in the same unit scope: CActorUnit[Queen] and
    CActorUnit[VSF_Venn]'); the unit sets its own Name and ReviveType (a concrete parent's tokens stay resolved: Venn
    showed 'Queen'); every attachment actor is created by an event."""
    cat = _cat(c); A = CU.actor_events(); out = []
    if not cat['units']: return [P('no custom units')]
    di = c.files.get('DocumentInfo', b'').decode('utf-8', 'replace')
    stack = 'liberty_campaign' if 'SC2Campaign' in di and 'VoidMulti' not in di else 'multiplayer'
    acts = {el.get('unitName'): (i, el) for i, el in cat['actors'].items() if el.tag == 'CActorUnit'}
    creates = set()
    for i, el in cat['actors'].items():
        for on in el.findall('On'):
            m = re.match(r'Create (\w+)$', on.get('Send') or '')
            if m: creates.add(m.group(1))
    _ov = {(d.get('cls'), d.get('id')) for d in c.manifest.get('custom', []) if d.get('kind') == 'override'}
    for u, uel in cat['units'].items():
        if ('CUnit', u) in _ov: continue    # declared stock override (builder card button)
        if uel.get('parent') == 'MISSILE': continue    # projectile ammo unit
        if uel.find('Name') is None and uel.get('parent') in _facts()['units']:
            out.append(F('unit %s inherits its Name from %s (shows "%s" in game); set Name="Unit/Name/%s"' % (u, uel.get('parent'), uel.get('parent'), u)))
        if uel.find('ReviveType') is None and uel.get('parent') in _facts()['units']:
            out.append(F('unit %s inherits ReviveType %s: a revive brings back the stock unit' % (u, uel.get('parent'))))
        if u not in acts:
            if not K.morph_form_of(cat, u): out.append(F('custom unit %s has no CActorUnit' % u))
            continue
        aid, ael = acts[u]; par = ael.get('parent'); pa = A.get(par) or {}
        slots = (pa.get('events') or {}).get(stack, pa.get('own_slots', {})); n_on = (pa.get('n_on') or {}).get(stack)
        full = (pa.get('full') or {}).get(stack, {})
        # merge simulation (Hollin Reach v2): parent's merged On array from local data, then the child's edits; an index
        # edit past the root slots 0-5 is a FAIL by itself (the live client's deep slot numbers differ from our data: the
        # game printed "invalid Send field" for slots 80-82, 88-98 and 91-94 and an empty event for a gap slot)
        merged = {int(k): dict(Terms=slots.get(k, ''), Send=v[0], Target=(v[1] if len(v) > 1 else '')) for k, v in full.items()}
        over = {}
        for on in ael.findall('On'):
            k = on.get('index'); t = (on.get('Terms') or '').strip(); sd = (on.get('Send') or '').strip()
            if on.get('removed') == '1': continue
            if k is not None:
                ki = int(k)
                if ki >= CU.ROOT_SLOTS:
                    out.append(F('actor %s edits On slot %s by index: only the root slots 0-%d may be edited (deep slot numbers differ in the live client; append the complete event instead)' % (aid, k, CU.ROOT_SLOTS - 1)))
                if not sd:
                    out.append(F('actor %s slot %s is edited without Send: write the complete event (Terms + Send), never rely on the parent slot' % (aid, k)))
                if n_on is not None and ki >= n_on:
                    out.append(F('actor %s re-points slot %s, past the end of %s\'s %s On array (%d slots): the event gets an empty Send and the gap empty events' % (aid, k, par, stack, n_on)))
                cur = dict(merged.get(ki) or {}); cur.update({x: on.get(x) for x in ('Terms', 'Send', 'Target') if on.get(x) is not None})
                merged[ki] = cur; over[k] = cur.get('Terms', '')
            if not t: out.append(F('actor %s has an event with empty Terms%s (in game: "Has event without a triggering message")' % (aid, ' at slot %s' % k if k else '')))
            if k is None and not sd:
                out.append(F('actor %s event "%s" has no Send (in game: "Has event with invalid Send field")' % (aid, t)))
        for ki, e in sorted(merged.items()):
            if not (e.get('Terms') or '').strip() or not (e.get('Send') or '').strip():
                out.append(F('actor %s: merged event at slot %d has empty Terms or Send (%r)' % (aid, ki, e)))
        stale = [(k, t) for k, t in slots.items() if int(k) < CU.ROOT_SLOTS and over.get(k, t) == t and u not in t]
        if stale:
            out.append(F('actor %s (parent %s) still reacts to stock events %s: it is created for stock %s units and never for %s '
                         '(fallback sphere; two unit actors in one scope)' % (aid, par, sorted({t for _, t in stale})[:3], A[par]['unitName'], u)))
        own_app = [on.get('Terms') or '' for on in ael.findall('On') if on.get('index') is None]
        full_ev = (A[par].get('full') or {}).get(stack, {})
        for k, t in slots.items():
            if int(k) >= CU.ROOT_SLOTS:
                # Stock construction-actor creation (Create <stock>Build) must NOT be
                # copied to a custom-model clone: bound to the stock unit it never
                # finishes and its dark warp overlay stays (built darker than preplaced).
                if (full_ev.get(k) or [''])[0].startswith('Create ') and (full_ev.get(k) or [''])[0].endswith('Build'):
                    continue
                want = re.sub(r'(?<=[. ])%s(?=\.|;|$|\s)' % re.escape(A[par]['unitName']), u, t)
                if want not in own_app:
                    out.append(F('actor %s lacks the appended own event "%s" (deep stock slot %s of %s)' % (aid, want, k, par)))
        terms = [over.get(k, t) for k, t in slots.items()] + [on.get('Terms') or '' for on in ael.findall('On')]
        if not any(t.startswith('UnitBirth.%s' % u) for t in terms) and par in A:
            out.append(F('actor %s has no UnitBirth.%s creation event' % (aid, u)))
        for k, t in over.items():
            if t and re.search(r'Unit(Birth|Revive|Construction|Death)\.(\w+)', t) and re.search(r'\.(\w+)', t).group(1) not in cat['units']:
                out.append(F('actor %s slot %s reacts to stock unit events (%s)' % (aid, k, t)))
        # inherited deep Create events that still name a stock unit fire for stock units placed in the map
        pun = A[par]['unitName'] if par in A else None
        if pun:
            placed = {x['type'] for x in c.units}
            full = (A[par].get('full') or {}).get(stack, {})
            deep = [(k, t) for k, t in slots.items() if int(k) >= CU.ROOT_SLOTS and (full.get(k) or [''])[0].startswith('Create')
                    and re.search(r'^Unit(Birth|Revive|Construction)\.%s(Burrowed|Flying)?\b' % re.escape(pun), t)]
            for st in sorted(placed & {pun, pun + 'Burrowed', pun + 'Flying'}):
                for k, t in deep:
                    out.append(F('map places stock %s while %s clones its actor: the inherited deep Create event %s (slot %s, not re-pointable by index) gives stock units the clone actor too' % (st, aid, t, k)))
    for i, el in cat['actors'].items():
        if el.get('parent') == 'ModelAddition':
            own = [on.get('Terms') for on in el.findall('On') if (on.get('Send') or '') == 'Create']
            if i not in creates and not any(t and any(t.startswith('UnitBirth.' + u) for u in cat['units']) for t in own):
                out.append(F('attachment %s is never created (no unit actor sends Create %s)' % (i, i)))
    return out or [P('%d custom units: own actor events, name, revive type and attachments wired (static; editor and game unverified)' % len(cat['units']))]

# ------------------------------------------------------------------ abilities
@check('ability_slots_unique', ['GEN-CUSTOM-03'], 'static')
def ability_slots_unique(c):
    """At most one CAbilAttack and one CAbilMove per custom unit (merged stock AbilArray + map edits), no stock
    morph ability left on a custom unit (it turns the unit back into a stock unit), and the map's data edits no stock
    unit (related morph units such as BattlecruiserHelios stay untouched). The dependency mix behind 'Too many
    CAbilAttack abilities for BattlecruiserHeliosMorph' is checked by dependency_stack."""
    cat = _cat(c); Fx = _facts(); out = []
    atk, mov = set(Fx['attack_abils']), set(Fx['move_abils'])
    atk |= {i for i, el in cat['abilities'].items() if el.tag == 'CAbilAttack'}; mov |= {i for i, el in cat['abilities'].items() if el.tag == 'CAbilMove'}
    morph = {a for u in Fx['units'].values() for a in u.get('morph', [])}
    pre = c.manifest.get('prefix') or CU.PREFIX          # an embedded mod names its own prefix (e.g. XX_); its stock overrides are checked in custom_content
    _ov = {(d.get('cls'), d.get('id')) for d in c.manifest.get('custom', []) if d.get('kind') == 'override'}
    for u, el in cat['units'].items():
        if ('CUnit', u) in _ov: continue    # declared stock override with reason (build button)
        if not u.startswith(pre): out.append(F('map data edits the stock unit %s (morph and clone units of it change too)' % u)); continue
        par = el.get('parent'); lst = list(CU.abil_arrays().get(par, []) if par not in cat['units'] else [])
        for ab in el.findall('AbilArray'):
            if ab.get('index', '').isdigit():
                k = int(ab.get('index'))
                while len(lst) <= k: lst.append('')
                lst[k] = '' if ab.get('removed') == '1' else ab.get('Link', lst[k])
            elif ab.get('Link'): lst.append(ab.get('Link'))
        a = [x for x in lst if x in atk]; m = [x for x in lst if x in mov]; mo = [x for x in lst if x in morph]
        if len(a) > 1: out.append(F('unit %s has %d CAbilAttack abilities %s' % (u, len(a), a)))
        if len(m) > 1: out.append(F('unit %s has %d CAbilMove abilities %s' % (u, len(m), m)))
        if mo: out.append(F('unit %s keeps stock morph abilities %s: morphing turns it into a stock unit' % (u, mo)))
    return out or [P('%d custom units: one attack and one move ability each, no stock morphs, no stock unit edited' % len(cat['units']))]

# ------------------------------------------------------------------ scale
BAND = CU.SCALE_BAND
@check('scale_justified', ['GEN-CUSTOM-04'], 'static')
def scale_justified(c):
    """A custom unit whose model scale is outside 0.85-1.15 needs a declared reason and a visible cue (manifest
    scale_reason/scale_cue, and its own name used in a player-facing line), Heroic for non-structures (Blizzard's
    scaled uniques Hyperion 1.5, Brutalisk 2.0, KerriganChar 1.9 are Heroic, named units), radii scaled with the model
    (Hyperion: Radius 2.5 vs Battlecruiser 1.25) and a footprint for structures (CellBlock x3: Footprint6x6). Pre-placed
    units with an Objects Scale outside the band FAIL too (Blizzard campaign maps scale only beacons and props)."""
    cat = _cat(c); Fx = _facts()['units']; out = []
    meta = {d['id']: d for d in c.manifest.get('custom', []) if d.get('kind') == 'unit'}
    scales = {}
    for i, el in cat['models'].items():
        s = el.find('ScaleMax'); scales[i] = float(s.get('value').split(',')[0]) if s is not None else 1.0
    gs = K._strings(c, 'GameStrings.txt'); ts = K._strings(c, 'TriggerStrings.txt')
    text = c.script + '\n'.join(v for k, v in gs.items() if not k.startswith('Unit/Name/')) + '\n'.join(ts.values())
    acts = {el.get('unitName'): el for el in cat['actors'].values() if el.tag == 'CActorUnit'}
    for u, el in cat['units'].items():
        a = acts.get(u); mdl = a.find('Model').get('value') if a is not None and a.find('Model') is not None else None
        sc = scales.get(mdl, 1.0)
        if BAND[0] <= sc <= BAND[1]: continue
        base = Fx.get(_base(u, cat), {}); d = meta.get(u, {})
        if not d.get('scale_reason') or not d.get('scale_cue'): out.append(F('unit %s is scaled %.2f without a declared reason and visible cue' % (u, sc)))
        name = gs.get('Unit/Name/' + u, '')
        if not name or name not in text: out.append(F('unit %s (scaled %.2f): its name "%s" is never shown in a line, objective or briefing' % (u, sc, name)))
        if not base.get('structure') and not (el.find("Attributes[@index='Heroic']") is not None): out.append(F('unit %s is scaled %.2f but not Heroic' % (u, sc)))
        r = el.find('Radius')
        if 'radius' in base and (r is None or abs(float(r.get('value')) - base['radius'] * sc) > 0.25 * base['radius'] * sc):
            out.append(F('unit %s: Radius does not follow the model scale %.2f (stock %.2f)' % (u, sc, base['radius'])))
        if base.get('structure') and el.find('Footprint') is None: out.append(F('structure %s is scaled %.2f on the stock footprint' % (u, sc)))
    for o in c.units:
        s = o['el'].get('Scale')
        if s and not K.A.is_mineral(o['type']) and not K.A.is_geyser(o['type']):
            v = float(s.split(',')[0])
            if not BAND[0] <= v <= BAND[1] and not o['type'].startswith('Beacon'): out.append(F('placed %s scaled %.2f in Objects' % (o['type'], v)))
    return out or [P('no unit scaled outside %.2f-%.2f without reason, cue, radius and footprint' % BAND)]

# ------------------------------------------------------------------ dependency stack
STACKS = None
def stacks():
    global STACKS
    if STACKS is None: STACKS = json.load(open(os.path.join(os.path.dirname(CU.__file__), 'data', 'stack_units.json')))
    return STACKS
def map_deps(c):
    out = []
    for m in re.finditer(rb'<Value>([^<]+)</Value>', c.files.get('DocumentInfo', b'')):
        v = m.group(1); b = re.match(rb'(bnet:[^/<]+)/', v)
        if b: out.append(b.group(1))
        elif v.startswith(b'file:Mods/'): out.append(v)        # a local mod (StarSkillForge .SC2Mod in the Mods folder)
    return out
def local_mod_delivery(map_path, mod_file):
    """(True, where) when Mods/<mod_file> sits beside the map's folder or one level up AND a README.md in that delivery
    root names Mods/<mod_file> (install steps); else (False, why)."""
    d = os.path.dirname(os.path.abspath(map_path))
    for root in (d, os.path.dirname(d)):
        mp = os.path.join(root, 'Mods', mod_file)
        if os.path.exists(mp):
            rd = os.path.join(root, 'README.md')
            if os.path.exists(rd) and ('Mods/' + mod_file) in open(rd, encoding='utf-8', errors='replace').read(): return True, mp
            return False, 'Mods/%s is there but no README.md beside it names Mods/%s with install steps' % (mod_file, mod_file)
    return False, 'no Mods/%s beside the map or one folder up' % mod_file

def stack_of(deps):
    """Name of the single stack these dependencies form, or None when they mix stacks."""
    d = set(x.decode() if isinstance(x, bytes) else x for x in deps); S = stacks()['stacks']; mp = set(S['multiplayer'])
    loc = {x for x in d if x.startswith('file:Mods/')}
    if loc:
        # a local StarSkillForge mod sits ON TOP of the complete multiplayer stack (it is written against Void Multi)
        return 'vsf_local_mod' if len(loc) == 1 and (d - loc) == mp else None
    if any(x.startswith(('bnet:StarSkillForge', 'bnet:VibeStarForge')) for x in d):
        return 'vsf_mod' if {x for x in d if not x.startswith(('bnet:StarSkillForge', 'bnet:VibeStarForge'))} <= mp - {'bnet:Void Multi (Mod)'} else None
    if any('(Campaign)' in x for x in d):
        return next((k for k, v in S.items() if k != 'multiplayer' and d <= set(v)), None)
    return 'multiplayer' if d <= mp else None
@check('dependency_stack', ['GEN-DEPS-02'], 'static')
def dependency_stack(c):
    """Exactly one dependency stack per map (multiplayer = Liberty/Swarm/Void/Void Multi; one campaign stack as in
    Blizzard's own maps, e.g. traynor01: Liberty (Mod), Liberty (Campaign), Liberty Story (Campaign); or a StarSkillForge
    mod). Mixing a campaign layer with Void Multi gave The Molt 'Too many CAbilAttack/CAbilMove abilities for
    BattlecruiserHelios(Morph)'. Units used that only a campaign layer defines (e.g. Hercules) must be cloned into the
    map's data, not pulled in by a second stack."""
    deps = [x.decode() for x in map_deps(c)]; st = stack_of(deps); out = []
    if st is None: out.append(F('dependencies mix stacks: %s' % deps))
    for d in deps:
        if d.startswith('file:Mods/'):
            # a non-stock local mod only works when the player has it under <SC2>/Mods: the delivery must carry it
            # next to the map (Mods/<file> beside or above the map's folder) and a README must say where to put it
            # (an early mod test map: 'Dependency file could not be found (Mods/<Mod>.SC2Mod)'; better: embed the data)
            hit, how = local_mod_delivery(c.path, d[len('file:Mods/'):])
            if not hit: out.append(F('map depends on %s, which is not a stock mod and is not delivered next to the map (%s); embed its data in the map or ship Mods/%s beside it with install steps' % (d, how, d[len('file:Mods/'):])))
    camp = stacks()['campaign_only']; mine = set(_cat(c)['units'])
    have = {'liberty_campaign': 'liberty', 'swarm_campaign': 'swarm', 'void_campaign': 'void'}.get(st)
    allowed = set(camp.get(have, [])) if have else set()
    if have == 'swarm': allowed |= set(camp['liberty'])
    calls = re.findall(r'\b(?:UnitCreate|vsf_\w+)\(([^;]*)\);', c.script)    # unit ids handed to spawn/drop calls, not runtime comparisons
    used = {o['type'] for o in c.units} | {x for a in calls for x in re.findall(r'"(\w+)"', a)}
    for u in sorted(used):
        if u in mine: continue
        src = [k for k, v in camp.items() if u in v and u not in K._ids().get('units', [])]
        if src and u not in allowed: out.append(F('unit %s is only in the %s campaign data, not in the declared stack %s: clone it into the map data' % (u, src[0], st)))
    return out or [P('one dependency stack (%s); every used unit is in it or in the map data' % st)]

# ------------------------------------------------------------------ start forces
START_FAIL = 26.0     # Blizzard campaign: player pre-placed army supply, 32 missions with a pre-placed army: median 17, p75 26, p90 34
@check('start_forces', ['MIS-START-03'], 'static', kinds=('mission',))
def start_forces(c):
    """The player's pre-placed army (no workers, no structures; custom units count as their stock parent) stays at
    or below 26 supply (p75 of Blizzard's campaign missions) unless the brief gives START_FORCES_WHY."""
    cat = _cat(c); Fx = _facts()['units']; out = []
    why = (c.brief() or {}).get('START_FORCES_WHY', '')
    for p in [p for p in c.mi['players'] if p['control'] == 1]:
        sup = 0.0; n = 0
        for u in c.units:
            if u['player'] != str(p['id']): continue
            f = Fx.get(_base(u['type'], cat), {})
            if f.get('structure') or f.get('worker'): continue
            sup += max(0.0, f.get('food', 0)); n += f.get('food', 0) > 0
        if sup > START_FAIL and len(why) < 25: out.append(F('player %d starts with %g army supply in %d units (Blizzard p75 %g, median 17) without START_FORCES_WHY' % (p['id'], sup, n, START_FAIL)))
        else: out.append(P('player %d starts with %g army supply%s' % (p['id'], sup, ' (START_FORCES_WHY given)' if sup > START_FAIL else '')))
    return out

# ------------------------------------------------------------------ natural grouping
def clusters(pts, link=2.5, minn=4):
    seen = set(); res = []
    for i in range(len(pts)):
        if i in seen: continue
        comp = [i]; seen.add(i); k = 0
        while k < len(comp):
            a = pts[comp[k]]; k += 1
            for j, b in enumerate(pts):
                if j not in seen and math.hypot(a['x'] - b['x'], a['y'] - b['y']) <= link: seen.add(j); comp.append(j)
        if len(comp) >= minn: res.append([pts[q] for q in comp])
    return res
def row_share(g, tol=0.1):
    on = set(); n = len(g)
    for i, j in itertools.combinations(range(n), 2):
        a, b = g[i], g[j]; dx, dy = b['x'] - a['x'], b['y'] - a['y']; L = math.hypot(dx, dy)
        if L < 1e-6: continue
        ux, uy = dx / L, dy / L
        line = [k for k in range(n) if abs(-(g[k]['x'] - a['x']) * uy + (g[k]['y'] - a['y']) * ux) < tol]
        if len(line) < 4: continue
        ts = sorted((g[k]['x'] - a['x']) * ux + (g[k]['y'] - a['y']) * uy for k in line)
        gaps = [t2 - t1 for t1, t2 in zip(ts, ts[1:])]; m = sum(gaps) / len(gaps)
        if m > 0 and max(abs(x - m) for x in gaps) <= 0.15 * m: on.update(line)
    return len(on) / n
def facing_share(g):
    return collections.Counter(round(u['r'] % 360, 0) for u in g).most_common(1)[0][1] / len(g)
@check('natural_grouping', ['MIS-PLACE-02'], 'static', kinds=('mission',))
def natural_grouping(c):
    """Pre-placed army units (players other than 0/15, no workers or structures) stand in loose natural groups. A
    cluster (>= 4 units within 2.5) is regular when >= 50 % stand on evenly spaced straight lines and >= 75 % share one
    facing. Blizzard's 49 campaign maps: at most 3.8 % of army units in regular clusters, largest 8. FAIL above 5 % or
    any regular cluster above 8 units. Helper: sc2forge.placement.loose_group."""
    cat = _cat(c); Fx = _facts()['units']; pts = []
    for u in c.units:
        if u['player'] in (None, '0', '15'): continue
        f = Fx.get(_base(u['type'], cat))
        if not f or f.get('structure') or f.get('worker'): continue
        r = float(u['el'].get('Rotation', '0')); pts.append(dict(x=u['x'], y=u['y'], r=math.degrees(r), pl=u['player'], t=u['type']))
    bad = []
    for pl in set(p['pl'] for p in pts):
        for g in clusters([p for p in pts if p['pl'] == pl]):
            rs, fs = row_share(g), facing_share(g)
            if rs >= 0.5 and fs >= 0.75: bad.append((pl, len(g), g[0]['t'], round(rs, 2), round(fs, 2)))
    n = len(pts); nb = sum(b[1] for b in bad); share = nb / n if n else 0
    if share > 0.05 or any(b[1] > 8 for b in bad):
        return [F('%d of %d pre-placed army units (%.0f %%) stand in straight rows or grids with one facing (Blizzard max 3.8 %%, 8 per group): %s' % (nb, n, 100 * share, bad[:5]))]
    return [P('%d army units; %.1f %% in regular groups (limit 5 %%, 8 per group)' % (n, 100 * share))]

# ------------------------------------------------------------------ invulnerable units
CUE_WORDS = re.compile(r'invulnerab|shield|untouchable|cannot be (hurt|harmed|damaged)|can\'t be (hurt|harmed|damaged)|protected|barrier', re.I)
@check('invulnerable_cue', ['MIS-INVULN-01'], 'static', kinds=('mission',))
def invulnerable_cue(c):
    """A unit the script makes invulnerable (UnitSetState(..., c_unitStateInvulnerable, true)) needs a visible cue
    and an explaining line, or must be declared out of reach (manifest unit_setup with out_of_reach). Cue: an actor
    message or attachment sent to it in the script (ActorSend/ActorCreate/vsf_Tint/vsf_QuestMark/UnitSetCustomValue
    names are not enough), or a custom unit with an attachment; explanation: a vsf_Say or objective text mentioning
    invulnerability or a shield. The Molt: the Tessaly was invulnerable until phase 3 with no cue and no line."""
    sc = c.script; out = []
    ids = re.findall(r'UnitSetState\(([^,]+), c_unitStateInvulnerable, true\)', sc)
    if not ids: return [P('no scripted invulnerable unit')]
    reach = {str(d.get('id') if isinstance(d, dict) else d[0]) for d in c.manifest.get('unit_setup', []) if isinstance(d, dict) and d.get('out_of_reach')}
    lines = re.findall(r'(?:vsf_Say|ObjectiveCreate|ObjectiveSetDescription|UIDisplayMessage)\([^;]*;', sc)
    explained = any(CUE_WORDS.search(l) for l in lines)
    cued = bool(re.search(r'vsf_InvulnCue|ActorSend\([^;]*(Shield|Create)', sc))
    txt = c.text('Design_Brief.md')
    if txt is not None and not re.search(r'^KEY_TARGETS:.*invulnerable-until', txt, re.M):
        out.append(F('the script makes %d unit(s) invulnerable but the brief has no "KEY_TARGETS: <unit> :: invulnerable-until-<phase> :: why" line; prefer letting key targets be destroyable early (KEY_TARGETS: <unit> :: destroyable-early :: consequence)' % len(ids)))
    for i in ids:
        m = re.search(r'UnitFromId\((\d+)\)', i); uid = m.group(1) if m else i.strip()
        if uid in reach: continue
        if not cued: out.append(F('%s is made invulnerable with no visible cue (shield/effect actor via vsf_InvulnCue or ActorSend)' % uid))
        if not explained: out.append(F('%s is made invulnerable and no transmission or objective explains it' % uid))
    return out or [P('%d invulnerable units: each has a visible cue and an explaining line, or is out of reach' % len(ids))]

# ------------------------------------------------------------------ hero kit (MIS-HERO-10, MIS-HERO-14)
HERO_SPEED_REF = (2.25, 1.3)    # Blizzard campaign Kerrigan (K5Kerrigan, KerriganGhostLab): Speed 2.25, creep x1.3
NEEDS_HATCH = {'SpawnLarva': 'Spawn Larva needs a player Hatchery/Lair/Hive',
               'QueenBuild': 'Creep Tumor needs creep the hero stands on (a player Hatchery or creep tumor)'}
HATCH = re.compile(r'^(Hatchery|Lair|Hive|CreepTumor\w*)$')
_POS = None
def card_positions():
    global _POS
    if _POS is None: _POS = json.load(open(os.path.join(os.path.dirname(CU.__file__), 'data', 'card_positions.json')))
    return _POS

def _heroes(cat):
    forms = {u for u, el in cat['units'].items() if el.find('ReviveType') is not None and el.find('ReviveType').get('value') != u}
    return [(u, el) for u, el in cat['units'].items() if el.find("Attributes[@index='Heroic']") is not None], forms

@check('hero_stock_kit', ['MIS-HERO-10'], 'static')
def hero_stock_kit(c):
    """A campaign hero (Heroic custom unit) is built like Blizzard's (rewritten 2026-12-09 after Hollin Reach v2, where
    Venn was 'a normal weak Queen' with Creep Tumor): (1) its own unit WITHOUT a stock parent, so no stock ability, morph
    or card slot leaks in (K5Kerrigan pattern, custom.hero_unit); (2) hero-grade strength: life >= max(250, 1.6 x the
    stock unit it looks like), armour >= 1, life regeneration >= 0.5; (3) speed above Blizzard's hero reference (2.25,
    creep x1.3) needs HERO_STATS_OK: <unit> :: <reason and cue>; (4) every kit ability other than attack/stop/move and
    its own burrow pair has HERO_ABILITY_USE: <ability> :: <where and why the player uses it in this mission>;
    Enemy bosses are exempt: placed only for computer players, or script-created and declared ENEMY_HERO: <unit> :: <role>.
    (5) Spawn Larva and Creep Tumor only with a player Hatchery/creep source on the map; (6) a map-made ability needs
    HERO_ABILITY_OK: <ability> :: <stock model and purpose> (no mission-only gimmicks)."""
    cat = _cat(c); out = []; Fa = _facts()['units']; A = CU.actor_events()
    t = c.text('Design_Brief.md') or ''
    stats_ok = {m.group(1) for m in re.finditer(r'^HERO_STATS_OK:\s*(\w+)\s*::\s*\S.{24,}$', t, re.M)}
    abil_ok = {m.group(1) for m in re.finditer(r'^HERO_ABILITY_OK:\s*(\w+)\s*::\s*\S.{24,}$', t, re.M)}
    use = {m.group(1) for m in re.finditer(r'^HERO_ABILITY_USE:\s*(\w+)\s*::\s*\S.{24,}$', t, re.M)}
    heroes, forms = _heroes(cat)
    acts = {el.get('unitName'): el for el in cat['actors'].values() if el.tag == 'CActorUnit'}
    users = {str(p['id']) for p in c.manifest.get('players', []) if p.get('control') == 'user'}
    hatch = any(HATCH.match(u['type']) for u in c.units if str(u['player']) in users)
    morph_into = {a: i.get('Unit') for a, el in cat['abilities'].items() if el.tag == 'CAbilMorph' for i in el.iter('InfoArray') if i.get('Unit')}
    n = 0
    for u, el in heroes:
        if u in forms: continue
        owners = {str(x['player']) for x in c.units if x['type'] == u}
        boss = {m.group(1) for m in re.finditer(r'^ENEMY_HERO:\s*(\w+)\s*::\s*\S.{9,}$', t, re.M)}
        if owners and not owners & users: continue                  # placed only for computer players: an enemy boss
        if not owners and (u in boss or u.replace('VSF_', '') in boss): continue   # script-created boss declared in the brief
        n += 1
        if el.get('parent'):
            out.append(F('hero %s is built on the stock unit %s: it inherits its abilities, morphs and card (Venn v2: a plain Queen with Creep Tumor); build it as its own unit (custom.hero_unit)' % (u, el.get('parent'))))
            continue
        fv = lambda k, d=0.0: float(el.find(k).get('value')) if el.find(k) is not None else d
        ael = acts.get(u); look = (A.get(ael.get('parent')) or {}).get('unitName') if ael is not None else None
        base = (Fa.get(look) or {}).get('lifemax', 0)
        need = max(CU.Catalog.HERO_MIN['life_abs'], CU.Catalog.HERO_MIN['life_factor'] * base)
        if fv('LifeMax') < need: out.append(F('hero %s has %d life; a hero needs at least %d (250 or 1.6 x its stock look %s %d): hero-grade strength' % (u, fv('LifeMax'), need, look, base)))
        if fv('LifeArmor') < CU.Catalog.HERO_MIN['armor']: out.append(F('hero %s has armour %.0f; heroes have at least 1' % (u, fv('LifeArmor'))))
        if fv('LifeRegenRate') < CU.Catalog.HERO_MIN['regen']: out.append(F('hero %s regenerates %.2f life/s; a hero regenerates at least 0.5 (Kerrigan 2)' % (u, fv('LifeRegenRate'))))
        if (fv('Speed') > HERO_SPEED_REF[0] + 1e-6 or fv('SpeedMultiplierCreep', 1.0) > HERO_SPEED_REF[1] + 1e-6) and u not in stats_ok:
            out.append(F('hero %s moves faster than Blizzard\'s hero reference (speed %.2f, creep x%.2f > 2.25 / x1.3) without HERO_STATS_OK: %s :: <reason and cue>' % (u, fv('Speed'), fv('SpeedMultiplierCreep', 1.0), u)))
        links = [a.get('Link') for a in el.findall('AbilArray') if a.get('Link')]
        for a in links:
            if a in ('attack', 'stop', 'move') or (a in morph_into and morph_into[a] in cat['units']): continue
            if a in NEEDS_HATCH and not hatch: out.append(F('hero %s has %s: %s, and the player has none on this map (Venn v2 Creep Tumor)' % (u, a, NEEDS_HATCH[a])))
            if a not in use: out.append(F('hero %s: ability %s has no HERO_ABILITY_USE: %s :: <where and why the player uses it in this mission>' % (u, a, a)))
            if a in cat['abilities'] and a not in abil_ok:
                out.append(F('hero %s has the map-made ability %s without HERO_ABILITY_OK: %s :: <stock model and gameplay purpose> (no mission-only gimmicks)' % (u, a, a)))
    return out or [P('%d heroes built as own units with hero-grade stats and a used kit' % n)]

@check('hero_card_positions', ['MIS-HERO-14'], 'static')
def hero_card_positions(c):
    """Every button a custom unit places with Row/Column sits where Blizzard puts that face: on campaign heroes first
    (data/card_positions.json 'heroes', e.g. BurrowDown Row 2 Column 4 like K5Kerrigan), else on the Liberty base card
    (Hollin Reach v2: Venn's Burrow sat on column 3, the VoidMulti multiplayer slot; Sasbe: 'x=3 statt x=4')."""
    cat = _cat(c); P_ = card_positions(); out = []; n = 0
    compact = None
    for u, el in cat['units'].items():
        card_of = {}
        for ci, card in enumerate(el.findall('CardLayouts')):
            idx = card.get('index')
            for bb in card.findall('LayoutButtons'):
                card_of[id(bb)] = int(idx) if idx is not None and idx.isdigit() else ci
        for b in el.iter('LayoutButtons'):
            f, r, k = b.get('Face'), b.get('Row'), b.get('Column')
            if f is None or r is None or k is None: continue
            ref = P_['heroes'].get(f) or P_['base'].get(f)
            if not ref: continue
            n += 1
            if [int(r), int(k)] != list(ref):
                if b.get('Type') == 'Passive' and int(r) == 1:
                    continue  # GEN-UI-03: passive buttons belong in the second row
                if compact is None:
                    import checks_command_cards
                    compact = checks_command_cards.compacted_cards(c)
                if (u, card_of.get(id(b), -1)) in compact:
                    continue  # GEN-UI-02: moved to close gaps left by buttons some players cannot see
                out.append(F('%s: button %s at row %s column %s; Blizzard places it at row %d column %d' % (u, f, r, k, ref[0], ref[1])))
    return out or [P('%d custom buttons at Blizzard positions' % n)]


# ------------------------------------------------------------------ morph allow-list (MIS-TECH-02)
def player_unit_types(c):
    users = {str(p['id']) for p in c.manifest.get('players', []) if p.get('control') == 'user'}
    ts = {u['type'] for u in c.units if str(u['player']) in users}
    for m in re.finditer(r'UnitCreate\(\s*\d+\s*,\s*"(\w+)"\s*,[^,]*,\s*(\d+)\s*,', c.script):
        if m.group(2) in users: ts.add(m.group(1))
    return ts, users

def unit_morphs(c, t):
    """Morph abilities a unit type has: stock facts; custom clones inherit their parent's minus removed abilities;
    custom units add the morphs recorded in the manifest (e.g. a hero's own burrow pair)."""
    Fu = _facts()['units']; meta = {m['id']: m for m in c.manifest.get('custom', []) if m.get('kind') == 'unit'}
    out = set(); removed = set(); cur = t; n = 0
    while cur in meta and n < 6:
        removed |= {r[1] if isinstance(r, (list, tuple)) else r for r in meta[cur].get('removed_abilities') or []}
        out |= set(meta[cur].get('morphs') or []); cur = meta[cur].get('parent'); n += 1
    if cur: out |= {a for a in (Fu.get(cur) or {}).get('morph', []) if a not in removed}
    return out

@check('player_morphs', ['MIS-TECH-02'], 'static', kinds=('mission',))
def player_morphs(c):
    """Player units show only morphs the mission lets them use (Hollin Reach v2: Zergling->Baneling and Hydralisk->Lurker
    buttons with no nest; Sasbe: 'only abilities and morphs usable in the mission'). Every morph ability of a player unit
    (placed or created by the script) is either listed in the brief's MORPHS_ALLOWED: <ids> :: <reason> or switched off in
    the script with TechTreeAbilityAllow(<player>, AbilityCommand("<id>", 0), false) (MapProject.allow_morphs does this).
    Applies to NO_BASE missions (no way to build a nest or research); base missions follow their tech tree (MIS-TECH-01)."""
    t = c.text('Design_Brief.md') or ''
    if not re.search(r'^NO_BASE:', t, re.M):
        return [P('base mission: the player can build what morphs need; denied tech follows MIS-TECH-01')]
    ts, users = player_unit_types(c)
    if not users: return [P('no user player')]
    m = re.search(r'^MORPHS_ALLOWED:\s*([^:\n]*?)\s*::\s*\S.{9,}$', t, re.M)
    allowed = {x.strip() for x in (m.group(1) if m else '').replace(';', ',').split(',') if x.strip() and x.strip().lower() != 'none'}
    off = {(p, a) for p, a in re.findall(r'TechTreeAbilityAllow\(\s*(\d+)\s*,\s*AbilityCommand\("(\w+)",\s*\d+\)\s*,\s*false\s*\)', c.script)}
    out = []; n = 0
    for u in sorted(ts):
        for a in sorted(unit_morphs(c, u)):
            n += 1
            if a in allowed: continue
            if all((p, a) in off for p in users): continue
            out.append(F('player unit %s has the morph %s: list it in MORPHS_ALLOWED: <ids> :: <reason> if the mission lets the player use it, else switch it off (TechTreeAbilityAllow false, MapProject.allow_morphs)' % (u, a)))
    for a in sorted(allowed & {a for p, a in off}):
        out.append(F('morph %s is both in MORPHS_ALLOWED and switched off in the script' % a))
    return out or [P('%d player-unit morphs: allowed in the brief or switched off' % n)]
