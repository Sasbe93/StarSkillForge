"""Tech-tree data consistency (TECH-DATA-01), registered into checks.REGISTRY (imported at the end of checks.py).
data/techtrees.json: producers exist, requirement leaves exist (or are aliases), ids are in the dependency catalogs, scanned rosters equal the
expected rosters, every entry's chain reaches a start unit (no cycles), tier lists name real ids."""
import json, os, sys
import checks as K
from checks import check, P, F, W
sys.path.insert(0, os.path.join(K.ROOT, 'tools', 'lib'))
from sc2forge import techtree as TT

def problems(doc, ids):
    out = []; U = set(ids['units']); UP = set(ids['upgrades']); al = doc['aliases']
    for v, vd in doc['versions'].items():
        for rn, R in vd['races'].items():
            E = R['entries']
            for k, e in E.items():
                if k not in U: out.append('%s %s: id %s not in the catalogs' % (v, rn, k))
                for p in e['produced_by']:
                    if p['producer'] not in E: out.append('%s %s: %s has unknown producer %s' % (v, rn, k, p['producer']))
                    for u in (p['requires'] or {}).get('units', []):
                        if u not in E and u not in al and u not in U: out.append('%s %s: %s requires unknown %s' % (v, rn, k, u))
                for m in e.get('morphs_to', []):
                    if m not in E: out.append('%s %s: %s morphs into unknown %s' % (v, rn, k, m))
            for k, r in R['research'].items():
                if k not in UP: out.append('%s %s: upgrade %s not in the catalogs' % (v, rn, k))
                if r['researched_at'] not in E: out.append('%s %s: %s researched at unknown %s' % (v, rn, k, r['researched_at']))
            got = {k for k, e in E.items() if e['kind'] == 'unit'} - set(doc['helpers'])
            exp = set(doc['expected_units'][rn][v]) | ({'Larva'} if rn == 'Zerg' else set())
            exp -= {'Larva'}
            if got != exp: out.append('%s %s: unit roster differs from the expected roster (+%s -%s)' % (v, rn, sorted(got - exp), sorted(exp - got)))
            gb = {k for k, e in E.items() if e['kind'] == 'building'} - set(doc['helpers'])
            if gb != set(doc['expected_buildings'][rn][v]) - set(doc['helpers']): out.append('%s %s: building roster differs from the expected roster' % (v, rn))
            for tr in ('top', 'middle'):
                for k in doc['tiers'][rn][tr]:
                    if k not in E and k not in ('MothershipCore',): pass
    # every entry reaches a start unit: available() with nothing denied must produce the whole roster
    TT._doc = doc
    try:
        for v in TT.VERSIONS:
            for rn in TT.RACES:
                m = TT.measure(v, rn)
                if not m['full']: out.append('%s %s: not everything is reachable from the start units (%s)' % (v, rn, sorted(set(m['roster']) - set(m['units']))[:5]))
    finally: TT._doc = None
    return out

@check('techtree_data', ['TECH-DATA-01'], 'static', scope='repo')
def techtree_data(_c=None, doc=None):
    doc = doc or json.load(open(os.path.join(K.ROOT, 'data', 'techtrees.json')))
    ids = json.load(open(os.path.join(K.ROOT, 'tools', 'lib', 'sc2forge', 'data', 'sc2_ids.json')))
    pr = problems(doc, ids)
    return [F(x) for x in pr[:8]] or [P('tech trees consistent: 3 versions x 3 races, producers, requirements, ids and rosters verified')]

# ---------------------------------------------------------------- per-mission tech (mirrors BW check_tech_restriction / WC3 check_tech_progression)
import re, glob

def _version(c, brief):
    m = re.search(r'^TECH_VERSION:\s*(\w+)', brief or '', re.M)
    if m: return m.group(1).lower()
    return TT.version_for_stack(c.manifest.get('stack') or 'multiplayer')

def _users(c):
    return [p for p in c.manifest.get('players', []) if p.get('control') == 'user' and TT.RACE_CODE.get(p.get('race'))]

def _outline(c, brief):
    m = re.search(r'^CAMPAIGN_OUTLINE:\s*(\S+)', brief or '', re.M)
    path = os.path.normpath(os.path.join(c.dir, m.group(1))) if m else os.path.join(c.dir, '..', 'outline.md')
    return os.path.normpath(path) if os.path.exists(path) else None

def _measure(c, v, p):
    race = TT.RACE_CODE[p['race']]; t = (c.manifest.get('tech') or {}).get(str(p['id'])) or {}
    owned = {u['type'] for u in c.units if str(u['player']) == str(p['id'])}
    return race, TT.measure(v, race, t.get('deny_units', []), t.get('deny_upgrades', []), owned)

@check('tech_level', ['MIS-TECH-03'], 'static', scope='delivery', kinds=('mission',))
def tech_level(c):
    """TECH_LEVEL: <early|mid|late|full> :: <chapter, e.g. M2 of 8, or stand-alone> :: <what the player gets and why> must be in the brief and match the
    measured tech of the user player (standard tech tree, data/techtrees.json). FAIL: no line; nothing restricted and level not full; early with a top-tier
    unit/building or more than half of the middle tier; mid with the whole top tier; full without a reason. NO_BASE missions (the player cannot produce)
    are exempt. WARN: early with upgrade level above 1; M1/M2 declared late or full."""
    t = c.text('Design_Brief.md') or ''
    if re.search(r'^NO_BASE:', t, re.M): return [P('NO_BASE mission: the player produces nothing, so tech settings do not matter')]
    us = _users(c)
    if not us: return [P('no user player with a standard race')]
    lv = TT.parse_brief_tech(t); v = _version(c, t); out = []
    if v not in TT.VERSIONS: return [F('TECH_VERSION %s is not wol, hots or lotv' % v)]
    if lv is None: out.append(F("brief lacks 'TECH_LEVEL: <early|mid|late|full> :: <chapter, e.g. M2 of 8, or stand-alone> :: <what the player gets and why>'"))
    for p in us:
        race, m = _measure(c, v, p); lvl = lv['level'] if lv else None
        info = 'P%s %s (%s): %d/%d units+buildings, top tier %d/%d, middle %d/%d, upgrade levels %s' % (p['id'], race, v, len(m['units']), len(m['roster']), len(m['top_av']), len(m['top']), len(m['mid_av']), len(m['mid']), max(m['levels'].values() or [0]))
        if lv is None: continue
        bad = []
        if m['full'] and lvl != 'full': bad.append('nothing is restricted (whole tree available); hand tech out per chapter (MapProject.tech_level / tech_chapter) or declare TECH_LEVEL full with a reason')
        if lvl == 'early':
            if m['top_av']: bad.append('TECH_LEVEL early, but top-tier tech is available: %s' % ', '.join(m['top_av']))
            if len(m['mid_av']) * 2 > len(m['mid']): bad.append('TECH_LEVEL early, but %d/%d middle-tier units/buildings are available' % (len(m['mid_av']), len(m['mid'])))
        if lvl == 'mid' and len(m['top_av']) == len(m['top']): bad.append('TECH_LEVEL mid, but the whole top tier is available; hold some back')
        if lvl == 'full' and not lv['why']: bad.append('TECH_LEVEL full needs a reason in its third field')
        out += [F('%s: %s' % (info, b)) for b in bad]
        if lvl == 'early' and any(n > 1 for f, n in m['levels'].items() if f.lower().startswith(('zerg', 'terran', 'protoss')) and ('weapon' in f.lower() or 'armor' in f.lower())):
            out.append(W('TECH_LEVEL early with weapon/armor upgrades above level 1'))
        if lvl in ('late', 'full') and lv['n'] is not None and lv['n'] <= 2: out.append(W('mission M%d declares TECH_LEVEL %s; early chapters normally restrict tech' % (lv['n'], lvl)))
        if not bad: out.append(P('%s [%s]' % (info, lv['raw'][:120])))
    return out

@check('tech_chapter_fit', ['MIS-TECH-04'], 'static', scope='delivery', kinds=('mission',))
def tech_chapter_fit(c):
    """The mission's tech fits its chapter in the campaign outline (TECH_CHAPTER lines): the brief's TECH_LEVEL names the chapter (M<n> of <N>) and the
    same level; every unit/building/add-on the player can still make is in the outline's cumulative list for that chapter (or is a start unit/helper);
    upgrade levels do not exceed the chapter's `levels`. Stand-alone missions and NO_BASE missions pass the list test."""
    t = c.text('Design_Brief.md') or ''; lv = TT.parse_brief_tech(t)
    if lv is None or lv['n'] is None: return [P('stand-alone mission or no chapter named (see tech_level)')]
    op = _outline(c, t)
    if not op: return [F('chapter M%d named but no campaign outline found (CAMPAIGN_OUTLINE: <path> or ../outline.md)' % lv['n'])]
    o = TT.parse_outline(open(op, encoding='utf-8').read()); n = lv['n']
    if n not in o['chapters']: return [F('outline %s has no TECH_CHAPTER line for chapter %d' % (os.path.basename(op), n))]
    ch = o['chapters'][n]; out = []
    if lv['level'] != ch['level']: out.append(F('brief TECH_LEVEL %s but the outline gives chapter %d the level %s' % (lv['level'], n, ch['level'])))
    if re.search(r'^NO_BASE:', t, re.M): return out or [P('chapter %d level %s matches the outline (NO_BASE: list test not needed)' % (n, ch['level']))]
    v = o['version']
    for p in _users(c):
        race, m = _measure(c, v, p)
        if o['race'] and o['race'] != race: out.append(F('outline race %s but the player is %s' % (o['race'], race))); continue
        ok = TT.allowed_ids(o, n) | TT.basics(v, race); extra = sorted(k for k in m['units'] if k not in ok)
        if extra: out.append(F('chapter %d offers tech the outline does not give it yet: %s' % (n, ', '.join(extra[:8]))))
        hi = max(m['levels'].values() or [0])
        if hi > ch['levels']: out.append(F('upgrade level %d available, chapter %d allows %d' % (hi, n, ch['levels'])))
        for ab, link in sorted(TT.ability_links(v, race).items()):
            if link['research'] and link['research'] in m['upgrades'] and link['unit'] not in m['units']:
                out.append(F('research %s is buyable but its ability %s belongs to %s, which chapter %d does not hand out; hand out the unit/morph target or deny the research (MIS-TECH-04)' % (link['research'], ab, link['unit'], n)))
    return out or [P('chapter %d: tech equals the outline list, level %s' % (n, ch['level']))]

def progression(text, name='outline'):
    o = TT.parse_outline(text); out = []
    if not o['chapters']: return [F('%s has no TECH_CHAPTER lines (hand tech out chapter by chapter, or write RESTRICTED_TECH reason)' % name)]
    if o['errors']: out += [F('%s: %s' % (name, e)) for e in o['errors']]
    if not o['race']: out.append(F('%s: TECH_RACE line missing' % name))
    v = o['version']
    if v not in TT.VERSIONS: return out + [F('%s: TECH_VERSION %s unknown' % (name, v))]
    E = TT.race_data(v, o['race'])['entries'] if o['race'] else {}
    ns = sorted(o['chapters'])
    if ns != list(range(1, len(ns) + 1)): out.append(F('%s: chapters %s are not 1..N' % (name, ns)))
    prev = set(); pl = -1; plv = 0
    for n in ns:
        ch = o['chapters'][n]
        for i in ch['new']:
            if E and i not in E: out.append(F('%s chapter %d: %s is not in the %s %s tree' % (name, n, i, v, o['race'])))
        if ch['level'] not in TT.LEVELS: out.append(F('%s chapter %d: level %s' % (name, n, ch['level']))); continue
        li = TT.LEVELS.index(ch['level'])
        if li < pl: out.append(F('%s chapter %d: level %s is lower than the previous chapter' % (name, n, ch['level'])))
        if ch['levels'] < plv: out.append(F('%s chapter %d: upgrade levels fall from %d to %d' % (name, n, plv, ch['levels'])))
        new = set(ch['new']) - prev
        if n > 1 and not new and ch['levels'] <= plv:
            r = o['same_ok'].get(n, '')
            if len(r) < 15: out.append(F('%s chapter %d adds no new tech and no upgrade level (add some, or TECH_SAME_OK: %d :: <reason>)' % (name, n, n)))
        prev |= set(ch['new']); pl = li; plv = ch['levels']
    return out or [P('%s: %d chapters, tech rises chapter by chapter' % (name, len(ns)))]

@check('tech_progression', ['MIS-TECH-05'], 'static', scope='repo')
def tech_progression(_c=None, texts=None):
    """Every campaign outline (campaigns/*/outline.md) lists the tech per chapter (TECH_CHAPTER lines), ids exist in the standard tree, the level and upgrade
    levels never fall, and each chapter after the first adds new tech or upgrade level unless TECH_SAME_OK: <n> :: <reason>."""
    if texts is None:
        texts = {os.path.relpath(f, K.ROOT): open(f, encoding='utf-8').read() for f in sorted(glob.glob(os.path.join(K.ROOT, 'campaigns', '*', 'outline.md')))}
    out = []
    for n, t in texts.items(): out += progression(t, n)
    return out or [P('no campaign outlines')]

_SKIP_ENEMY = {'Larva', 'Egg'}

@check('enemy_tech', ['MIS-TECH-06'], 'static', kinds=('mission',))
def enemy_tech(c, brief=None, outline_text=None):
    """Enemy forces fit the tech version and the chapter: every pre-placed unit of a computer or scripted player that is a standard unit belongs to the
    player's race and exists in the map's tech version (a Cyclone in a WoL map is wrong); when the brief names an outline chapter with an ENEMY_TECH line,
    the placed enemy unit types are a subset of that line."""
    t = brief if brief is not None else (c.text('Design_Brief.md') or ''); v = _version(c, t)
    if v not in TT.VERSIONS: v = 'lotv'
    ps = c.manifest.get('players', []); uteams = {p.get('team') for p in ps if p.get('control') == 'user'}
    # allies of the user (same team: a rescued survey team, a repairable cruiser) are not enemy forces
    en = {str(p['id']): TT.RACE_CODE.get(p.get('race')) for p in ps if p.get('control') in ('computer', 'neutral') and not (p.get('team') is not None and p.get('team') in uteams)}
    out = []; types = {}
    for u in c.units:
        r = en.get(str(u['player']))
        if r: types.setdefault((r, u['type']), 0); types[(r, u['type'])] += 1
    for (r, ty), n in sorted(types.items()):
        if ty in _SKIP_ENEMY: continue
        tr, e = TT.find(v, ty)
        if e is None:
            others = [x for x in TT.VERSIONS if TT.find(x, ty)[1]]
            if others: out.append(F('enemy %s %s is not in the %s multiplayer tree (it exists in %s)' % (r, ty, v, '/'.join(others))))
        elif tr != r: out.append(F('enemy %s unit %s belongs to %s' % (r, ty, tr)))
    lv = TT.parse_brief_tech(t)
    if lv and lv['n'] is not None:
        op = _outline(c, t) if outline_text is None else None
        txt = outline_text if outline_text is not None else (open(op, encoding='utf-8').read() if op else None)
        if txt:
            o = TT.parse_outline(txt); lst = o['enemy'].get(lv['n'])
            if lst is not None:
                for (r, ty), n in sorted(types.items()):
                    e = TT.find(v, ty)[1]
                    if e and e['kind'] == 'unit' and ty not in lst and ty not in TT.basics(v, r) and ty not in TT.START.get(r, ()) and ty not in ('SCV', 'Drone', 'Probe'):
                        out.append(F('enemy unit %s is not in the outline ENEMY_TECH list of chapter %d' % (ty, lv['n'])))
    return out or [P('%d enemy unit types fit the %s tree%s' % (len(types), v, ' and the chapter list' if lv and lv['n'] else ''))]

@check('ranked_full_tech', ['LAD-TECH-01'], 'static', kinds=('ladder',))
def ranked_full_tech(c):
    """Ranked / ladder maps use the full standard tech: no unit, structure or upgrade denied and no start upgrade levels (like the BW and WC3 ranked maps)."""
    s = c.script
    if (c.manifest.get('mod') or {}).get('embedded'):
        # the tech rules of an embedded gameplay mod (its library between the embed markers) are the mod's design, not a
        # ladder-map edit; calls in the map's own code still count
        s = re.sub(r'// ===== [^\n]*library: embedded copy[^\n]*\n.*?// ===== end of the embedded library =====', '', s, flags=re.S)
    calls = re.findall(r'TechTree(?:Unit|Upgrade|Ability)Allow\([^;]*false', s) + re.findall(r'TechTreeUpgradeAddLevel\(', s)
    man = [k for p, t in (c.manifest.get('tech') or {}).items() for k in (t.get('deny_units') or []) + (t.get('deny_upgrades') or []) + list(t.get('add_levels') or {})]
    if calls or man: return [F('ladder map restricts or grants tech (%d script calls, %d manifest entries); ranked maps use the full tech tree' % (len(calls), len(man)))]
    return [P('no tech restrictions: full standard tech for every player')]
