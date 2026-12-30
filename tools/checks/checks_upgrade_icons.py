#!/usr/bin/env python3
"""GEN-UPGRADE-01: weapon/armor info icons of custom units match an upgrade line per level, and upgrades affect them.

The unit info panel shows a weapon icon (CWeapon Icon) and an armor icon (CActorUnit LifeArmorIcon). Stock attack and
armor upgrades switch these icons to the level 1-3 variants with "Set Weapon,<id>,Icon" / "Set Actor,<id>,LifeArmorIcon"
entries on their Level1..Level3 upgrades, and raise damage (Effect,<damage effect>,Amount) or armor
(Unit,<id>,LifeArmor) on the leader upgrade. A custom weapon without an Icon shows the default "missing" icon, and a
custom unit that no upgrade lists keeps its level 0 icon and gains nothing.

  python3 tools/checks/checks_upgrade_icons.py <map.SC2Map | mod.SC2Mod | folder> [--notes Design_Brief.md ...]

For every custom unit (and every unit that carries a custom weapon) the check resolves the visible weapons and the
unit actor, follows parent chains into the stock multiplayer stack (derived table data/stock_upgrade_icons.json.gz),
and reports FAIL when
  - a visible weapon has no icon or the default missing icon, or an icon that is not the level 0 icon of an upgrade line
    and not a stock weapon icon that stock itself leaves outside every line (for example a static defence),
  - the icon belongs to a line but some Level1..Level3 upgrade of that line does not set the weapon icon to that level,
  - the armor icon is missing or is not a level 0 armor icon of an upgrade line (buildings: the stock building armor
    icon), or a level upgrade does not set the actor armor icon,
  - an attack line whose icon the weapon shows does not raise any damage effect reachable from the weapon,
  - an armor line whose icon the actor shows does not raise the unit's LifeArmor, or not that of a burrowed form the
    unit morphs into.
A line  UPGRADE_ICON_OK: <unit or weapon id> :: <reason>  in Design_Brief.md or Design_Note.md exempts that id with a
specific reason. Unchanged stock units are the calibration set and are not judged.
Static only: a pass does not prove the icons or the upgrade effects in game; the unit test measures them."""
import copy, gzip, json, os, re, sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
TABLE = os.path.join(HERE, 'data', 'stock_upgrade_icons.json.gz')
RULE = 'GEN-UPGRADE-01'
MISSING = 'btn-missing-kaeo.dds'
NOTE_RE = re.compile(r'^\s*(?:[-*]\s*)?UPGRADE_ICON_OK:\s*(\S+)\s*::\s*(\S.*?)\s*$', re.M)
NOTE_FILES = ('Design_Brief.md', 'Design_Note.md')

def base(p):
    return (p or '').replace('/', '\\').split('\\')[-1].lower()

def fam(t):
    for p in ('CUnit', 'CWeapon', 'CActor', 'CUpgrade', 'CEffect', 'CAbil'):
        if t.startswith(p): return p
    return t

class Cat:
    def __init__(self):
        self.e = {}      # (fam, id) -> element
        self.stock_units = set(); self.stock_weapons = set()

    def add(self, el):
        i = el.get('id')
        if not i: return
        k = (fam(el.tag), i)
        if k not in self.e: self.e[k] = ET.Element(el.tag, {'id': i})
        d = self.e[k]
        for a, v in el.attrib.items():
            if a != 'id': d.set(a, v)
        for ch in el:
            idx = ch.get('index')
            if idx is not None:
                for old in list(d):
                    if old.tag == ch.tag and old.get('index') == idx: d.remove(old)
            d.append(copy.deepcopy(ch))

    def load_stock(self):
        t = json.loads(gzip.decompress(open(TABLE, 'rb').read()).decode())
        tags = {'weapons': 'CWeaponLegacy', 'units': 'CUnit', 'actors': 'CActorUnit', 'upgrades': 'CUpgrade',
                'effects': 'CEffectSet', 'morphs': 'CAbilMorph'}
        for sec, tag in tags.items():
            for i, d in t[sec].items():
                el = ET.Element(tag, {'id': i})
                if d.get('p'): el.set('parent', d['p'])
                if d.get('u'): el.set('unitName', d['u'])
                if sec == 'effects':
                    el.tag = d.get('tag', tag)
                    for v in d.get('links', []): ET.SubElement(el, 'EffectArray', {'value': v})
                    if d.get('amount'): ET.SubElement(el, 'Amount', {'value': '1'})
                for kd in d.get('k', []):
                    kd = dict(kd); tg = kd.pop('t')
                    ET.SubElement(el, tg, kd)
                self.add(el)
        self.stock_units = set(t['units']); self.stock_weapons = set(t['weapons'])

    def load_files(self, files):
        errs = []
        for n, b in sorted(files.items()):
            nn = n.replace('/', '\\')
            if not (nn.startswith('Base.SC2Data\\GameData\\') and nn.endswith('.xml')): continue
            try: root = ET.fromstring(b)
            except ET.ParseError as ex: errs.append('%s: %s' % (nn, ex)); continue
            for el in root: self.add(el)
        return errs

    def get(self, f, i): return self.e.get((f, i))

    def chain(self, f, i):
        out, seen = [], set()
        while i and (f, i) in self.e and i not in seen:
            seen.add(i); out.append(self.e[(f, i)]); i = self.e[(f, i)].get('parent')
        return out

    def field(self, f, i, tag):
        for e in self.chain(f, i):
            v = None
            for c in e:
                if c.tag == tag and c.get('value') is not None: v = c.get('value')
            if v is not None: return v
        return None

    def option(self, f, i, name):
        for e in self.chain(f, i):
            for c in e:
                if c.tag == 'Options' and c.get('index') == name: return c.get('value')
        return None

def _flag(cat, uid, name):
    for e in cat.chain('CUnit', uid):
        for c in e:
            if c.tag == 'FlagArray' and c.get('index') == name: return c.get('value') == '1'
    return False

def _stock_ancestor_without_armor_icon(cat, uid):
    e = cat.get('CUnit', uid)
    p = e.get('parent') if e is not None else None
    while p and p not in cat.stock_units:
        pe = cat.get('CUnit', p); p = pe.get('parent') if pe is not None else None
    if not p: return False
    acts = actors_for(cat, p)
    return bool(acts) and all(not cat.field('CActor', a, 'LifeArmorIcon') for a in acts) or not acts and p in cat.stock_units and not acts

def weapons_of(cat, uid):
    res = {}
    for e in reversed(cat.chain('CUnit', uid)):
        nxt = 0
        for c in e:
            if c.tag != 'WeaponArray': continue
            idx = int(c.get('index')) if c.get('index') is not None else nxt
            nxt = idx + 1
            if c.get('removed') == '1' or not c.get('Link'): res.pop(idx, None)
            else: res[idx] = c.get('Link')
    return [res[k] for k in sorted(res)]

def abilities_of(cat, uid):
    res = {}
    for e in reversed(cat.chain('CUnit', uid)):
        nxt = 0
        for c in e:
            if c.tag != 'AbilArray': continue
            idx = int(c.get('index')) if c.get('index') is not None else nxt
            nxt = idx + 1
            if c.get('removed') == '1' or not c.get('Link'): res.pop(idx, None)
            else: res[idx] = c.get('Link')
    return list(res.values())

def actors_for(cat, uid):
    out = []
    for (f, i), e in cat.e.items():
        if f == 'CActor' and e.tag == 'CActorUnit' and (e.get('unitName') or i) == uid: out.append(i)
    return sorted(out)

def upgrade_effects(cat, up):
    e = cat.get('CUpgrade', up)
    if e is None: return []
    return [c for c in e if c.tag == 'EffectArray']

def lines(cat):
    """Upgrade lines: leader id -> {'kind', 'l0': {icon: line}, 'levels': {n: set of (kind,id) whose icon is set to level n}}."""
    res = {}
    for (f, i), e in cat.e.items():
        if f != 'CUpgrade': continue
        m = re.match(r'(.+?)Level([1-3])$', i)
        if not m: continue
        lead, n = m.group(1), int(m.group(2))
        sets = []
        for c in e:
            if c.tag == 'EffectArray' and c.get('Operation') == 'Set':
                r = (c.get('Reference') or '').split(',')
                if len(r) == 3 and r[2] in ('Icon', 'LifeArmorIcon'):
                    sets.append((r[0], r[1], base(c.get('Value')), n))
        if not sets: continue
        L = res.setdefault(lead, {'sets': [], 'l0': {}})
        L['sets'] += sets
    # level 0 icons: weapon Icon / actor LifeArmorIcon ending in level0 whose level1 variant is set by the line
    for lead, L in res.items():
        l1 = {v for (_, _, v, n) in L['sets'] if n == 1}
        L['l1'] = l1
    # level 0 icon -> line. Prefer the line that sets that weapon/actor to the matching level 1 icon; a line may also
    # set icons of another line (for example a hidden melee weapon), so count matches per line.
    icon_owner = {}
    votes = {}
    base_icons = {}
    for (f, i), e in cat.e.items():
        if f == 'CWeapon':
            ic = cat.field('CWeapon', i, 'Icon')
            if ic: base_icons[('Weapon', i)] = base(ic)
        if f == 'CActor' and e.tag == 'CActorUnit':
            ic = cat.field('CActor', i, 'LifeArmorIcon')
            if ic: base_icons[('Actor', i)] = base(ic)
    for lead, L in res.items():
        for (k, i, v, n) in L['sets']:
            b0 = base_icons.get((k, i))
            if n == 1 and b0 and 'level0' in b0 and v == level_icon(b0, 1):
                votes.setdefault(b0, {}).setdefault(lead, 0)
                votes[b0][lead] += 1
    for b0, vs in votes.items():
        icon_owner[b0] = sorted(vs.items(), key=lambda x: (-x[1], x[0]))[0][0]
    return res, icon_owner

def level_icon(icon0, n):
    return re.sub(r'level0(\.dds)$', 'level%d\\1' % n, icon0)

def damage_effects(cat, wid):
    """Damage effect ids reachable from a weapon's Effect and DisplayEffect."""
    starts = [cat.field('CWeapon', wid, 'Effect'), cat.field('CWeapon', wid, 'DisplayEffect')]
    seen, todo, dmg = set(), [s for s in starts if s], set()
    while todo:
        x = todo.pop()
        if x in seen: continue
        seen.add(x)
        for e in cat.chain('CEffect', x):
            if e.tag == 'CEffectDamage': dmg.add(x)
            for c in e.iter():
                if c is e: continue
                for k in ('value', 'Effect', 'Link'):
                    v = c.get(k)
                    if v and ('CEffect', v) in cat.e: todo.append(v)
    return dmg

def burrowed_forms(cat, uid):
    out = set()
    for a in abilities_of(cat, uid):
        for e in cat.chain('CAbil', a):
            if not e.tag.startswith('CAbilMorph'): continue
            for c in e:
                if c.tag == 'InfoArray':
                    u = c.get('Unit')
                    if u is None and c.find('Unit') is not None: u = c.find('Unit').get('value')
                    if u and u != uid and ('CUnit', u) in cat.e and 'Burrow' in a + u: out.add(u)
    return sorted(out)

def armor_units_raised(cat, lead):
    s = set()
    for c in upgrade_effects(cat, lead):
        r = (c.get('Reference') or '').split(',')
        if len(r) == 3 and r[0] == 'Unit' and r[2] == 'LifeArmor':
            try:
                if float(c.get('Value') or 0) > 0: s.add(r[1])
            except ValueError: pass
    return s

def damage_raised(cat, lead):
    s = set()
    for c in upgrade_effects(cat, lead):
        r = (c.get('Reference') or '').split(',')
        if len(r) >= 3 and r[0] == 'Effect' and (r[2] == 'Amount' or r[2].startswith('AttributeBonus')):
            try:
                if float(c.get('Value') or 0) > 0: s.add(r[1])
            except ValueError: pass
    return s

def icon_set_levels(L, kind, oid, icon0):
    got = set()
    for (k, i, v, n) in L['sets']:
        if k == kind and i == oid and v == level_icon(icon0, n): got.add(n)
    return got

def judge(cat, files_notes):
    rows = []
    L, owner = lines(cat)
    exempt = {}
    for t in files_notes:
        for m in NOTE_RE.finditer(t): exempt[m.group(1)] = m.group(2)
    local_units = set(); local_weapons = set()
    for (f, i), e in cat.e.items():
        pass
    custom_units = [i for i in cat.local_units if i not in cat.stock_units]
    # stock units that carry a custom weapon are judged for that weapon too
    cand = set(custom_units)
    for u in cat.local_units:
        if any(w not in cat.stock_weapons for w in weapons_of(cat, u)): cand.add(u)
    armor_stock = {lead: armor_units_raised(cat, lead) for lead in L}
    raised_stock = {lead: damage_raised(cat, lead) for lead in L}
    stock_weapon_icons = set()
    for w in cat.stock_weapons:
        ic = cat.field('CWeapon', w, 'Icon')
        if ic: stock_weapon_icons.add(base(ic))
    building_icons = set()
    for (f, i), e in cat.e.items():
        if f == 'CActor' and e.tag == 'CActorUnit':
            ic = cat.field('CActor', i, 'LifeArmorIcon')
            if ic and 'building' in base(ic): building_icons.add(base(ic))
    n_checked = 0
    def F(msg, ids):
        if any(x in exempt for x in ids):
            rows.append(('PASS', '%s exempt by design note: %s' % (RULE, msg)))
        else:
            rows.append(('FAIL', '%s %s' % (RULE, msg)))
    for uid in sorted(cand):
        u = cat.get('CUnit', uid)
        if u is None: continue
        if _flag(cat, uid, 'NoDraw') and _flag(cat, uid, 'Unselectable'):
            continue   # hidden helper unit: never shown in the info panel
        is_building = False
        ws = [w for w in weapons_of(cat, uid) if cat.option('CWeapon', w, 'Hidden') != '1']
        for wid in ws:
            n_checked += 1
            ic = cat.field('CWeapon', wid, 'Icon')
            b = base(ic)
            if not ic or b == MISSING:
                F('unit %s weapon %s has no weapon icon (shows the default missing icon); set CWeapon Icon to the level 0 icon of its upgrade line' % (uid, wid), (uid, wid))
                continue
            lead = owner.get(b)
            if lead is None:
                if b in stock_weapon_icons: continue   # stock icon that stock leaves outside every attack line
                F('unit %s weapon %s icon %s is not the level 0 icon of an upgrade line' % (uid, wid, b), (uid, wid))
                continue
            if wid in cat.stock_weapons and uid in cat.stock_units: continue
            miss = [n for n in (1, 2, 3) if n not in icon_set_levels(L[lead], 'Weapon', wid, b)]
            if miss and wid not in cat.stock_weapons:
                F('unit %s weapon %s shows the %s line but %s does not set its icon to the level icon' % (uid, wid, lead, ', '.join('%sLevel%d' % (lead, n) for n in miss)), (uid, wid))
            raised = damage_raised(cat, lead)
            de = damage_effects(cat, wid)
            stock_raised = de & raised_stock.get(lead, set())
            if de and not (de & raised) and not (wid in cat.stock_weapons and not stock_raised):
                F('unit %s weapon %s shows the %s line but %s does not raise its damage (%s)' % (uid, wid, lead, lead, ', '.join(sorted(de))), (uid, wid))
        # armor
        acts = actors_for(cat, uid)
        if not acts and uid in custom_units:
            continue
        for aid in acts:
            ic = cat.field('CActor', aid, 'LifeArmorIcon')
            b = base(ic)
            n_checked += 1
            if not ic and _stock_ancestor_without_armor_icon(cat, uid):
                continue   # the stock parent shows no armor icon either (for example burrowed tumors)
            if not ic:
                F('unit %s actor %s has no armor icon; set LifeArmorIcon to the level 0 icon of its armor line' % (uid, aid), (uid,))
                continue
            lead = owner.get(b)
            if lead is None:
                if b in building_icons: continue
                F('unit %s actor %s armor icon %s is not the level 0 icon of an armor upgrade line' % (uid, aid, b), (uid,))
                continue
            miss = [n for n in (1, 2, 3) if n not in icon_set_levels(L[lead], 'Actor', aid, b)]
            if miss:
                F('unit %s actor %s shows the %s line but %s does not set its armor icon to the level icon' % (uid, aid, lead, ', '.join('%sLevel%d' % (lead, n) for n in miss)), (uid,))
            raised = armor_units_raised(cat, lead)
            par = u.get('parent')
            if uid not in raised and not (par in cat.stock_units and par not in armor_stock.get(lead, set())):
                F('unit %s shows the %s line but %s does not raise its LifeArmor' % (uid, lead, lead), (uid,))
            for bf in burrowed_forms(cat, uid):
                if bf in cat.stock_units: continue
                if bf not in raised:
                    F('burrowed form %s of %s is not raised by %s (Unit,%s,LifeArmor)' % (bf, uid, lead, bf), (uid, bf))
    return rows, n_checked

def check_files(files, note_texts=()):
    files = {k.replace('/', '\\'): v for k, v in files.items()}
    cat = Cat()
    cat.load_stock()
    # local ids before merge
    lu, lw = set(), set()
    for n, b in files.items():
        if n.startswith('Base.SC2Data\\GameData\\') and n.endswith('.xml'):
            try: root = ET.fromstring(b)
            except ET.ParseError: continue
            for el in root:
                if el.get('id') and el.tag.startswith('CUnit'): lu.add(el.get('id'))
                if el.get('id') and el.tag.startswith('CWeapon'): lw.add(el.get('id'))
    errs = cat.load_files(files)
    cat.local_units = lu
    rows = [('FAIL', '%s GameData XML does not parse: %s' % (RULE, e)) for e in errs]
    res, n = judge(cat, note_texts)
    rows += res
    fit, nf = fit_findings(cat, files, note_texts)
    rows += fit
    n += nf
    if not any(s == 'FAIL' for s, _ in rows):
        rows.append(('PASS', '%s %d weapon/armor icon entries of custom units checked' % (RULE, n)))
    return rows

def load_path(path):
    sys.path.insert(0, os.path.join(ROOT, 'tools', 'lib'))
    from sc2forge import reader
    return reader.read_folder(path) if os.path.isdir(path) else reader.read_archive(path)

def notes_near(path, files):
    texts = []
    d = os.path.abspath(path)
    dirs = [d, os.path.dirname(d)] if os.path.isdir(path) else [os.path.dirname(d)]
    for dd in dirs:
        for n in NOTE_FILES:
            p = os.path.join(dd, n)
            if os.path.exists(p):
                with open(p, encoding='utf-8', errors='replace') as fh: texts.append(fh.read())
    for n, b in files.items():
        if n.replace('/', '\\').split('\\')[-1] in NOTE_FILES: texts.append(b.decode('utf-8', 'replace'))
    return texts

def check_map(c):
    """run_all.py entry: weapon and armor info icons and upgrade effects of custom units in a map."""
    files = {k.replace('/', '\\'): v for k, v in c.files.items()}
    return check_files(files, notes_near(c.path, files))

def main():
    args = sys.argv[1:]
    notes = []
    while '--notes' in args:
        i = args.index('--notes'); notes.append(open(args[i + 1], encoding='utf-8', errors='replace').read()); del args[i:i + 2]
    if len(args) != 1: print(__doc__); sys.exit(2)
    files = load_path(args[0])
    rows = check_files(files, notes_near(args[0], files) + notes)
    for s, m in rows: print('%-4s %s' % (s, m))
    nf = sum(s == 'FAIL' for s, _ in rows)
    print('%d FAIL. Static only: does not prove icons or upgrade effects in game.' % nf)
    sys.exit(1 if nf else 0)



# GEN-UPGRADE-01 race and attack-type fit.
TRAITS = os.path.join(HERE, 'data', 'stock_unit_traits.json.gz')
BUILDING_ARMOR = {'btn-armor-zerg-building.dds', 'btn-upgrade-terran-buildingarmor.dds', 'btn-armor-protoss-buildingplating.dds'}


class Traits:
    def __init__(self, files):
        t = json.loads(gzip.decompress(open(TRAITS, 'rb').read()).decode())
        self.units = {k: dict(v) for k, v in t['units'].items()}
        self.weapons = {k: dict(v) for k, v in t['weapons'].items()}
        for n, b in sorted(files.items()):
            nn = n.replace('/', '\\')
            if not (nn.startswith('Base.SC2Data\\GameData\\') and nn.endswith('.xml')):
                continue
            try:
                root = ET.fromstring(b)
            except ET.ParseError:
                continue
            for e in root:
                i = e.get('id')
                if not i or not (e.tag == 'CUnit' or e.tag.startswith('CWeapon')):
                    continue
                store = self.units if e.tag == 'CUnit' else self.weapons
                d = store.setdefault(i, {})
                if e.get('parent'):
                    d['p'] = e.get('parent')
                for c in e:
                    if c.tag == 'Race' and c.get('value'):
                        d['race'] = c.get('value')
                    elif c.tag == 'Attributes' and c.get('index'):
                        d.setdefault('attr', {})[c.get('index')] = c.get('value') == '1'
                    elif c.tag == 'PlaneArray' and c.get('index'):
                        d.setdefault('plane', {})[c.get('index')] = c.get('value') == '1'
                    elif c.tag == 'FlagArray' and c.get('index') == 'Structure':
                        d['structure'] = c.get('value') == '1'
                    elif c.tag == 'Options' and c.get('index') == 'Melee':
                        d['melee'] = c.get('value') == '1'

    def get(self, store, i, key):
        seen = set()
        while i and i not in seen:
            seen.add(i)
            d = store.get(i)
            if d is None:
                return None
            if key in d:
                return d[key]
            i = d.get('p')
        return None

    def merged(self, store, i, key):
        out, chain, seen = {}, [], set()
        while i and i not in seen and i in store:
            seen.add(i)
            chain.append(store[i])
            i = store[i].get('p')
        for d in reversed(chain):
            out.update(d.get(key) or {})
        return out


def expected_lines(tr, uid, wid):
    """Expected weapon line and armor line (or 'building') for a unit, from race, plane, attributes and weapon melee."""
    race = tr.get(tr.units, uid, 'race')
    plane = tr.merged(tr.units, uid, 'plane')
    attr = tr.merged(tr.units, uid, 'attr')
    building = bool(tr.get(tr.units, uid, 'structure')) or bool(attr.get('Structure'))
    flyer = bool(plane.get('Air')) and not plane.get('Ground')
    melee = bool(tr.get(tr.weapons, wid, 'melee')) if wid else False
    weapon = armor = None
    if race == 'Zerg':
        weapon = 'ZergFlyerWeapons' if flyer else ('ZergMeleeWeapons' if melee else 'ZergMissileWeapons')
        armor = 'ZergFlyerArmors' if flyer else 'ZergGroundArmors'
    elif race == 'Prot':
        weapon = 'ProtossAirWeapons' if flyer else 'ProtossGroundWeapons'
        armor = 'ProtossAirArmors' if flyer else 'ProtossGroundArmors'
    elif race == 'Terr':
        if flyer:
            weapon, armor = 'TerranShipWeapons', 'TerranShipArmors'
        elif attr.get('Mechanical') and not attr.get('Biological'):
            weapon, armor = 'TerranVehicleWeapons', 'TerranVehicleArmors'
        else:
            weapon, armor = 'TerranInfantryWeapons', 'TerranInfantryArmors'
    if building:
        armor = 'building'
    return race, weapon, armor, building, flyer


def fit_findings(cat, files, note_texts):
    tr = Traits(files)
    L, owner = lines(cat)
    exempt = {}
    for t in note_texts:
        for m in NOTE_RE.finditer(t):
            exempt[m.group(1)] = m.group(2)
    rows = []
    n = 0

    def F(msg, ids):
        if any(x in exempt for x in ids):
            rows.append(('PASS', '%s exempt by design note: %s' % (RULE, msg)))
        else:
            rows.append(('FAIL', '%s %s' % (RULE, msg)))

    for uid in sorted(i for i in cat.local_units if i not in cat.stock_units):
        if _flag(cat, uid, 'NoDraw') and _flag(cat, uid, 'Unselectable'):
            continue
        race, _, armor_want, building, flyer = expected_lines(tr, uid, None)
        if race not in ('Zerg', 'Prot', 'Terr'):
            continue
        for wid in weapons_of(cat, uid):
            if cat.option('CWeapon', wid, 'Hidden') == '1':
                continue
            b = base(cat.field('CWeapon', wid, 'Icon'))
            lead = owner.get(b)
            if lead is None:
                continue   # missing or outside every line: reported by the icon check
            _, want, _, _, _ = expected_lines(tr, uid, wid)
            n += 1
            if want and lead != want:
                kind = 'air attack' if flyer else ('melee attack' if tr.get(tr.weapons, wid, 'melee') else 'ranged attack')
                F('unit %s weapon %s is a %s %s%s but shows the %s line; use the %s line'
                  % (uid, wid, race, kind, ' of a building' if building else '', lead, want), (uid, wid))
        for aid in actors_for(cat, uid):
            b = base(cat.field('CActor', aid, 'LifeArmorIcon'))
            if not b:
                continue
            n += 1
            if armor_want == 'building':
                if b not in BUILDING_ARMOR:
                    F('building %s actor %s shows armor icon %s; buildings use the stock building armor icon of their race'
                      % (uid, aid, b), (uid,))
                elif race and not {'Zerg': 'zerg', 'Prot': 'protoss', 'Terr': 'terran'}[race] in b:
                    F('building %s actor %s shows the building armor icon %s of another race' % (uid, aid, b), (uid,))
                continue
            if b in BUILDING_ARMOR:
                F('unit %s actor %s shows a building armor icon but is not a building' % (uid, aid), (uid,))
                continue
            lead = owner.get(b)
            if lead is None:
                continue
            if armor_want and lead != armor_want:
                F('unit %s actor %s is a %s %s unit but shows the %s armor line; use the %s line'
                  % (uid, aid, race, 'flying' if flyer else 'ground', lead, armor_want), (uid,))
    return rows, n


if __name__ == '__main__':
    main()
