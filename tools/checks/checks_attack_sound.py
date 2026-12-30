#!/usr/bin/env python3
"""GEN-SOUND-01: attacks of custom units must make fitting sounds (launch/swing sound plus a separate impact sound).

StarCraft II plays nothing and reports nothing when an attack references a CSound id that does not exist, or when a
custom weapon has no attack actor at all: the attack is simply silent. This check resolves, for every CUSTOM weapon,
the launch and impact sounds that its attack actors, created sound actors, beam actors and suicide death sounds play.

  python3 tools/checks/checks_attack_sound.py <map.SC2Map | mod.SC2Mod | folder> [--notes Design_Brief.md ...]

A custom weapon PASSES when
  (a) it resolves a launch/swing sound AND an impact sound (beam and breath weapons: start or loop counts as launch,
      end or impact counts as impact; suicide units: the suicide explosion sound counts as impact), or
  (b) its sound wiring is inherited unchanged from a stock parent (same actor or sound ids) whose pattern resolves at
      least one existing sound, or
  (c) the design note has a line  ATTACK_SOUND_OK: <weapon id> :: <reason>.
A custom weapon FAILS when a referenced sound id exists neither in the map/mod SoundData nor in stock (silent typo),
when it resolves no sound at all, or when its own new attack actor misses the launch or the impact sound without (c).
Sounds that only a model animation event can trigger (EventDataSound) are reported as WARN and need a (c) note,
because model files are not extracted.
Stock weapons are the calibration set (tools/selftest_attack_sound.py) and are never judged.
Static only: a pass does not prove the sounds are audible or fitting in game."""
import collections, difflib, gzip, os, re, sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
TABLE = os.path.join(HERE, 'data', 'stock_attack_sound_table.txt.gz')
RULE = 'GEN-SOUND-01'
NOTE_RE = re.compile(r'^\s*(?:[-*]\s*)?ATTACK_SOUND_OK:\s*(\S+)\s*::\s*(\S.*?)\s*$', re.M)
GENERIC_EFFECTS = {'Suicide', 'Kill', 'SplashDamage', 'MakePrecursor', 'RemovePrecursor', 'SuicideRemove'}
FAMS = ('CActor', 'CSound', 'CWeapon', 'CEffect', 'CUnit', 'CModel')

def fam(t):
    for p in FAMS:
        if t.startswith(p): return p
    return t

def _merge(old, new):
    """Catalog merge: attributes of the later entry win; children are appended (indexed arrays replace same index)."""
    for k, v in new.attrib.items(): old.set(k, v)
    for ch in new:
        idx = ch.get('index')
        if idx is not None:
            for oc in list(old):
                if oc.tag == ch.tag and oc.get('index') == idx: old.remove(oc)
        old.append(ch)
    return old

class DB:
    def __init__(self):
        self.d = collections.defaultdict(dict)      # family -> id -> element
        self.stock = collections.defaultdict(set)   # family -> stock ids
        self.local = collections.defaultdict(set)   # family -> ids defined in the checked map/mod

    def add(self, el, stock):
        if not isinstance(el.tag, str) or not el.get('id'): return
        f = fam(el.tag)
        if f not in FAMS: return
        if f == 'CSound' and el.tag != 'CSound': return
        i = el.get('id')
        if f == 'CWeapon' and el.get('effect') and el.find('Effect') is None:
            ET.SubElement(el, 'Effect', {'value': el.get('effect')})
        if i in self.d[f] and self.d[f][i] is None:
            # The compact stock table stores sound ids without XML; an override supplies the first XML entry.
            self.d[f][i] = el
        else:
            self.d[f][i] = _merge(self.d[f][i], el) if i in self.d[f] else el
        (self.stock if stock else self.local)[f].add(i)

    def load_stock(self, path=TABLE):
        for line in gzip.open(path, 'rt', encoding='utf-8').read().split('\n'):
            if not line: continue
            if line.startswith('S '): self.d['CSound'][line[2:]] = None; self.stock['CSound'].add(line[2:]); continue
            self.add(ET.fromstring(line), True)

    def load_files(self, files):
        errs = []
        for n in sorted(files):
            nn = n.replace('/', '\\')
            if not (nn.startswith('Base.SC2Data\\GameData\\') and nn.endswith('.xml')): continue
            try: root = ET.fromstring(files[n])
            except ET.ParseError as e: errs.append('%s: %s' % (nn, e)); continue
            for el in root: self.add(el, False)
        return errs

    # ---- helpers
    def chain(self, f, i):
        out = []; seen = set()
        while i and i not in seen and i in self.d[f]:
            seen.add(i); el = self.d[f][i]; out.append(el); i = el.get('parent')
        return out

    def is_stock(self, f, i):
        return i in self.stock[f] and i not in self.local[f]

_CACHE = {}
def stock_db():
    if 'db' not in _CACHE:
        db = DB(); db.load_stock(); db.index(); _CACHE['db'] = db
    return _CACHE['db']

# ------------------------------------------------------------------ indexing
CREATE = re.compile(r'^\s*(?:Create|\$\w+)\s+(\S+)\s*$')

# ------------------------------------------------------------------ indexing
CREATE = re.compile(r'^\s*(?:Create)\s+(\S+)(?:\s+(\S+))?\s*$')
TRIGGER = re.compile(r'(?:^|;)\s*(?:Effect|WeaponStart|WeaponStop|WeaponDamage|Weapon)\.([A-Za-z0-9_#*]+)')
ANY_TRIGGER = re.compile(r'(?:Effect|WeaponStart|WeaponStop|WeaponDamage)\.([A-Za-z0-9_#*]+)')

def split_first(t):
    return (t or '').split(';', 1)[0].strip()

def build_index(db):
    A = db.d['CActor']
    db.macros = {i: el for i, el in A.items() if el is not None and el.tag == 'CActorEventMacro'}
    db.ons = {}; db.eds = {}
    def macro(m, seen):
        if m in seen or m not in db.macros: return [], []
        seen.add(m); el = db.macros[m]
        ons = list(el.findall('On')); eds = list(el.findall('EventDataSound'))
        if el.get('parent'):
            a, b = macro(el.get('parent'), seen); ons += a; eds += b
        for mm in el.findall('Macros'):
            a, b = macro(mm.get('value'), seen); ons += a; eds += b
        return ons, eds
    for aid, el in A.items():
        if el is None or el.tag == 'CActorEventMacro': continue
        ons = []; eds = []
        for e in db.chain('CActor', aid):
            ons += list(e.findall('On')); eds += list(e.findall('EventDataSound'))
            for m in e.findall('Macros'):
                a, b = macro(m.get('value'), set()); ons += a; eds += b
        db.ons[aid] = ons; db.eds[aid] = eds
    db.sound_actors = {i for i, el in A.items() if el is not None and el.tag == 'CActorSound'}
    E = db.d['CEffect']
    db.eff_children = {}
    for i in E:
        kids = []
        for el in db.chain('CEffect', i):
            for ch in el.iter():
                if ch is el or not isinstance(ch.tag, str): continue
                if ch.tag == 'R':
                    if ch.get('v') not in kids: kids.append(ch.get('v'))
                    continue
                for a, v in ch.attrib.items():
                    if a in ('id', 'parent'): continue
                    if v in E and v != i and v not in kids: kids.append(v)
        db.eff_children[i] = kids
    ref = collections.defaultdict(set)
    for aid in db.ons:
        keys = set(actor_effect_keys(db, aid))
        for on in db.ons[aid]:
            keys |= set(TRIGGER.findall(on.get('Terms') or ''))
        for k in keys:
            if k and '#' not in k and k != '*': ref[k].add(aid)
    db.refidx = ref
    # unit -> its own unit actors. An inherited unitName belongs to the parent unit unless the actor declares its own.
    ua = collections.defaultdict(list)
    for aid, el in A.items():
        if el is not None and el.tag in ('CActorUnit', 'CActorMissile'):
            un = el.get('unitName')
            if not un:
                if aid in db.d['CUnit']: un = aid
                else:
                    for e in db.chain('CActor', aid)[1:]:
                        if e.get('unitName'):
                            # morph forms can share a parent actor; only inherit when the parent actor id is a template? keep exact
                            break
            if un and aid not in ua[un]: ua[un].append(aid)
    for aid, el in A.items():
        if el is None or el.tag != 'CActorUnit': continue
        for on in el.findall('On'):
            if (on.get('Send') or '').strip() != 'Create': continue
            t = (on.get('Terms') or '').strip()
            m = re.fullmatch(r'UnitBirth\.([A-Za-z0-9_]+)', t)
            if m and m.group(1) not in ua and m.group(1) in db.d['CUnit']:
                ua[m.group(1)].append(aid)
    db.unit_actors = dict(ua)
    db.unit_actor = {u: (u if u in ids else ids[0]) for u, ids in ua.items()}
    db.users = collections.defaultdict(list)
    for u in db.d['CUnit']:
        for w in dict.fromkeys(unit_weapons(db, u)): db.users[w].append(u)

DB.index = build_index

def is_unit_actor(el):
    return el is not None and el.tag == 'CActorUnit'

def actor_effect_keys(db, aid):
    out = []
    for a in ('effectAttack', 'effectLaunch', 'effectImpact', 'effectHit'):
        for e in db.chain('CActor', aid):
            if e.get(a) is not None:
                out.append(e.get(a)); break
    return out

def weapon_field(db, w, tag):
    for el in db.chain('CWeapon', w):
        xs = el.findall(tag)
        if xs:
            return (xs[-1].get('value') or '').replace('##id##', w)
    return ''

def weapon_effect(db, w):
    return weapon_field(db, w, 'Effect') or None

def eff_tree(db, root):
    seen = []; st = [root] if root else []; mem = set()
    while st:
        e = st.pop()
        if e in mem: continue
        mem.add(e); seen.append(e)
        if e in GENERIC_EFFECTS and e != root: continue
        st += list(reversed(db.eff_children.get(e, [])))
    return seen

def unit_weapons(db, u):
    res = {}
    for el in reversed(db.chain('CUnit', u)):
        for k, w in enumerate(el.findall('WeaponArray')):
            idx = w.get('index'); idx = int(idx) if idx is not None and idx.isdigit() else k
            if w.get('removed') == '1' or not w.get('Link'): res.pop(idx, None)
            else: res[idx] = w.get('Link')
    return [v for _, v in sorted(res.items())]

def field(db, f, i, tag):
    for el in db.chain(f, i):
        xs = el.findall(tag)
        if xs: return xs[-1].get('value') or ''
    return ''

def expand(db, s, aid):
    if s is None: return None
    ea = ''
    for e in db.chain('CActor', aid):
        if e.get('effectAttack'): ea = e.get('effectAttack'); break
    return s.replace('##id##', aid).replace('##effectAttack##', ea)

def sound_actor_sounds(db, i):
    for el in db.chain('CActor', i):
        out = []
        s = el.find('Sound')
        explicit = False
        if s is not None:
            explicit = True
            if s.get('value'): out.append(s.get('value').replace('##id##', i))
        for l in el.findall('Layers'):
            if l.get('Sound'): out.append(l.get('Sound').replace('##id##', i)); explicit = True
        if explicit: return out
    # a CActorSound without a Sound field plays the CSound that has the same id
    return [i] if i in db.d['CSound'] else []

def action_maps(db, aid):
    L = None; I = {}; D = {}; lc = None
    for el in reversed(db.chain('CActor', aid)):
        for ch in el:
            if ch.tag == 'LaunchAssets' and ch.get('Sound') is not None: L = (ch.get('Sound'), el.get('id'))
            elif ch.tag == 'ImpactMap' and ch.get('Sound') is not None: I[ch.get('index') or 'None'] = (ch.get('Sound'), el.get('id'))
            elif ch.tag == 'DamageMap' and ch.get('Sound') is not None: D[ch.get('index') or 'None'] = (ch.get('Sound'), el.get('id'))
    return L, I, D

def created(db, aid):
    out = []
    for on in db.ons.get(aid, []):
        m = CREATE.match(on.get('Send') or '')
        if m:
            out.append((m.group(1).replace('##id##', aid), on.get('Terms') or '', m.group(2)))
    return out

def linked(db, aid):
    out = []
    for tag in ('Missile', 'Beam'):
        v = expand(db, field(db, 'CActor', aid, tag), aid)
        if v: out.append(v)
    return out

IMPACT_NAME = re.compile(r'Impact|Hit(?![a-z]*(?:er))|End(?:$|[A-Z_0-9]|Sound)|Stop|Explod|Detonat|Death', re.I)
LAUNCH_NAME = re.compile(r'Launch|Start|Loop|Fire|Swing|Shoot|Cast|Charge|Inhale', re.I)

def sound_role(name, sound, terms=''):
    """Role of a sound actor: the event that starts it, then the actor and sound names."""
    first = split_first(terms)
    # explicit end/impact/hit phases
    if re.search(r'^WeaponStop\.|^WeaponDamage\.|^Effect\.[^.]+\.(Impact|Hit|Stop)\b', first):
        return 'impact'
    if re.search(r'DeathSuicide 1', terms): return 'impact'
    label = name
    if re.search(r'Impact|Explosion|Explode|Death', label, re.I): return 'impact'
    if LAUNCH_NAME.search(label): return 'launch'
    if IMPACT_NAME.search(label): return 'impact'
    if sound and re.search(r'Impact|Explos|Explode', sound, re.I): return 'impact'
    if sound and LAUNCH_NAME.search(sound): return 'launch'
    if sound and IMPACT_NAME.search(sound): return 'impact'
    if 'At Target' in terms or 'At Effect' in terms: return 'impact'
    return 'launch'

def resolve_ref(db, raw, aid, owner):
    """-> (existing sound ids, invalid referenced ids)."""
    if not raw: return [], []
    ref = expand(db, raw, aid)
    S = db.d['CSound']
    if ref in S: return [ref], []
    if ref in db.sound_actors:
        ss = sound_actor_sounds(db, ref)
        return [s for s in ss if s in S], [s for s in ss if s not in S]
    # naming-convention defaults of GenericAttackBase (##id##Launch / ##id##Impact) are optional
    if '##' in raw: return [], []
    if ref.startswith(aid) and db.is_stock('CActor', aid): return [], []
    return [], [ref]

def model_events(db, m):
    """CModel Events of type Sound/Actor, merged along the model's parent chain (child entries first)."""
    out = []
    for el in db.chain('CModel', m):
        for ev in el.findall('Events'):
            d = {c.tag: c.get('value') for c in ev if isinstance(c.tag, str)}
            d.update(ev.attrib)
            if d.get('Type') in ('Sound', 'Actor'): out.append(d)
        if el.findall('Events'): break
    return out

def actor_model(db, aid, u=None):
    v = field(db, 'CActor', aid, 'Model')
    if not v: v = aid
    return v.replace('##unitName##', u or aid).replace('##id##', aid)

ATTACK_ANIM = re.compile(r'^(Attack|Spell)', re.I)
NOISE_SOUND = re.compile(r'Footstep|MoveStart|MoveGrowl|StandWork|Foley', re.I)

def action_matches(db, a, real):
    """An action actor belongs to a weapon through any non-generic effect of that weapon's tree."""
    ks = set(actor_effect_keys(db, a))
    for on in db.ons.get(a, []):
        if (on.get('Send') or '').strip() == 'Create':
            ks |= set(TRIGGER.findall(on.get('Terms') or ''))
    return bool((ks - GENERIC_EFFECTS) & real)

def analyse(db, w, units):
    """Resolve the attack sounds of weapon w used by units (list of unit ids)."""
    A = db.d['CActor']; S = db.d['CSound']
    eff = weapon_effect(db, w)
    tree = eff_tree(db, eff or w)
    if eff and w in db.d['CEffect'] and w not in tree:
        # action actors sometimes listen to an effect named like the weapon
        tree = list(dict.fromkeys(tree + eff_tree(db, w)))
    disp = weapon_field(db, w, 'DisplayEffect')
    if disp and disp in db.d['CEffect']:
        # a display-only effect can name the hit effect that the weapon's action actor listens to
        if not eff or disp == eff:
            tree = list(dict.fromkeys(tree + eff_tree(db, disp)))
    keys = set(tree) | {w}
    if disp and not eff: keys.add(disp)
    real = {k for k in keys if k not in GENERIC_EFFECTS or k == w or k == eff}
    uactors = []
    for u in units:
        for ua in db.unit_actors.get(u, []):
            if (u, ua) not in uactors: uactors.append((u, ua))
    my_units = {ua for _, ua in uactors}
    actors = set()
    for k in real:
        for a in db.refidx.get(k, ()):
            el = A.get(a)
            if el is None: continue
            if el.tag in ('CActorUnit',) and a not in my_units: continue
            if k in GENERIC_EFFECTS and a not in my_units: continue
            if el.tag == 'CActorAction' and not action_matches(db, a, real): continue
            # missile actors of other weapons are reached through their own action actor
            if el.tag == 'CActorMissile' and a not in my_units:
                own = set(actor_effect_keys(db, a))
                own |= {t for on in el.findall('On') for t in TRIGGER.findall(on.get('Terms') or '')}
                if not (own & real): continue
            actors.add(a)

    L = []; I = []; ML = []; MI = []; invalid = []
    related = set()

    def add(role, refs, aid, model=False):
        for s in refs:
            if s in S:
                tgt = (ML if role == 'launch' else MI) if model else (L if role == 'launch' else I)
                if (s, aid) not in tgt: tgt.append((s, aid))
            else:
                item = (role, s, aid)
                if item not in invalid: invalid.append(item)

    # suicide: the weapon effect kills its own caster
    suicide = False
    for e in tree:
        el = db.d['CEffect'].get(e)
        if el is None: continue
        for ce in db.chain('CEffect', e):
            if ce.get('id') == 'Suicide': suicide = True
            loc = ce.findall('ImpactLocation')
            if ce.tag == 'CEffectDamage' and ce.findall('Flags') and any(f.get('index') == 'Kill' and f.get('value') == '1' for f in ce.findall('Flags')):
                if not loc or any((x.get('Value') or x.get('value')) == 'CasterUnit' for x in loc):
                    if e != 'Kill' : suicide = suicide or bool(loc)
            if e == 'Suicide': suicide = True
    for u, ua in uactors:
        for on in db.ons.get(ua, []):
            if 'DeathSuicide 1' in (on.get('Send') or '') and set(TRIGGER.findall(on.get('Terms') or '')) & real:
                suicide = True

    def relevant(terms):
        ts = set(TRIGGER.findall(terms))
        if not ts:
            return 'WeaponStart.*' in terms or 'WeaponStop.*' in terms
        return bool(ts & real) or '*' in ts

    seen = set()
    stack = [(a, A[a].tag == 'CActorUnit', '') for a in sorted(actors, reverse=True) if a in A]
    stack += [(ua, True, '') for _, ua in uactors]

    def fx_model(m, role, aid):
        if not m: return
        for d in model_events(db, m):
            p = d.get('Payload') or ''
            if d.get('Type') == 'Sound' and p in S:
                add(role, [p], aid + ':' + m, model=True)
            elif d.get('Type') == 'Actor' and p in db.sound_actors:
                add(role, sound_actor_sounds(db, p), aid + ':' + m, model=True)

    while stack:
        a, unitish, via = stack.pop()
        if (a, unitish) in seen or a not in A or A[a] is None: continue
        seen.add((a, unitish))
        el = A[a]
        if not unitish: related.add(a)

        if el.tag == 'CActorAction' and not unitish:
            Lv, Iv, Dv = action_maps(db, a)
            slots = []
            if Lv: slots.append(('launch', Lv))
            for v in list(Iv.values()) + list(Dv.values()): slots.append(('impact', v))
            for role, (raw, owner) in slots:
                ss, bad = resolve_ref(db, raw, a, owner)
                add(role, ss, a)
                add_bad = [('impact' if role == 'impact' else 'launch', b, a) for b in bad]
                for item in add_bad:
                    if item not in invalid: invalid.append(item)
            # models of the action actor (launch, impact, damage) may carry animation sound events
            declared = {}
            for e in reversed(db.chain('CActor', a)):
                for ch in e:
                    if ch.tag in ('LaunchAssets', 'ImpactMap', 'DamageMap') and ch.get('Model') is not None:
                        declared[(ch.tag, ch.get('index') or 'None')] = ch.get('Model')
            for (tag, _), m in declared.items():
                if '##' in m and e is not None:
                    m = expand(db, m, a)
                fx_model(m, 'launch' if tag == 'LaunchAssets' else 'impact', a)

        elif el.tag == 'CActorSound' and not unitish:
            terms = ' '.join((on.get('Terms') or '') for on in db.ons.get(a, []) if (on.get('Send') or '').strip() == 'Create')
            # choose the event that belongs to this weapon
            own = [(on.get('Terms') or '') for on in db.ons.get(a, [])
                   if (on.get('Send') or '').strip() == 'Create' and set(TRIGGER.findall(on.get('Terms') or '')) & real]
            t = own[0] if own else terms
            for s in sound_actor_sounds(db, a):
                add(sound_role(a, s, t), [s], a)

        elif not unitish:
            # model, missile, beam and other actors that represent the launch or the hit
            role = 'impact' if re.search(r'Impact|Hit', a) or re.search(r'\.(Impact|Hit)\b', via) else 'launch'
            own_terms = [on.get('Terms') or '' for on in db.ons.get(a, []) if set(TRIGGER.findall(on.get('Terms') or '')) & real
                         and (on.get('Send') or '').strip() == 'Create']
            if own_terms:
                role = 'impact' if (re.search(r'Impact|Hit', a) or re.search(r'\.(Impact|Hit)\b|At Target', own_terms[0])) else 'launch'
            m = actor_model(db, a)
            fx_model(m, role, a)
            v = field(db, 'CActor', a, 'Sound')
            if v: add(role, [expand(db, v, a)], a)
            imp = field(db, 'CActor', a, 'ImpactSoundActor')
            if imp:
                if imp in db.sound_actors: add('impact', sound_actor_sounds(db, imp), a)
                else: add('impact', [imp], a)

        # timers started by this attack
        timers = {}
        for on in db.ons.get(a, []):
            sd = (on.get('Send') or '').strip()
            if sd.startswith('TimerSet '):
                t = on.get('Terms') or ''
                if set(TRIGGER.findall(t)) & real or ('WeaponStart.*' in t):
                    timers[sd.split()[-1]] = t

        for c, terms, arg in created(db, a):
            if c not in A or A[c] is None: continue
            t = terms
            tm = re.search(r'TimerExpired;\s*TimerName\s+(\S+)', terms)
            if tm and tm.group(1) in timers: t = timers[tm.group(1)]
            if unitish:
                rel = bool(set(TRIGGER.findall(t)) & real) or ((t.startswith('WeaponStart.*') or t.startswith('WeaponStop.*')) and not suicide)
                if suicide and 'DeathSuicide 1' in t: rel = True
                # generic attack animation events on the unit actor
                if re.match(r'ModelEvent\.', t) and re.search(r'Attack', t, re.I): rel = True
                if not rel: continue
            else:
                ts = set(TRIGGER.findall(t))
                if ts and not (ts & real) and '*' not in ts: continue
            if c in db.sound_actors:
                role = 'impact' if suicide and 'DeathSuicide 1' in t else None
                ss = [arg.replace('##id##', a)] if arg else sound_actor_sounds(db, c)
                for s in ss:
                    add(role or sound_role(c, s, t if TRIGGER.search(t) else (via or t)), [s], c)
                related.add(c)
            else:
                if A[c].tag == 'CActorUnit': continue
                stack.append((c, False, t))

        if not unitish:
            for l in linked(db, a):
                if l in A and A[l] is not None and A[l].tag != 'CActorUnit':
                    stack.append((l, False, ''))

    # animation events of the unit model
    for u, ua in uactors:
        # a morph form that shares another unit's actor uses that actor's model
        owner = A[ua].get('unitName') or u
        m = actor_model(db, ua, owner)
        named = {}
        for e in reversed(db.eds.get(ua, [])):
            nm = e.get('Name') or ''
            if nm: named[nm] = e.get('Sound') or ''
        used = set()
        for e in db.eds.get(ua, []):
            nm = e.get('Name') or ''; s = e.get('Sound') or ''
            if not s or not nm: continue
            s = s.replace('##unitName##', u).replace('##id##', ua)
            if re.search(r'Attack|Hit|Impact|Strike|Fire|Swing|Bite|Melee', nm, re.I) or w in nm:
                role = 'impact' if re.search(r'Impact|Hit', nm + ' ' + s, re.I) else 'launch'
                add(role, [s], ua + ':' + nm, model=True); used.add(nm)
        for d in model_events(db, m):
            an = d.get('Anim') or ''
            nm = d.get('Name') or ''
            p = d.get('Payload') or ''
            if d.get('Type') == 'Sound':
                s = p if p and p != 'None' else named.get(nm, '')
                if not s or s in ('None',): continue
                attack = an.lower().startswith('attack')
                named_attack = bool(re.search(r'Attack|Impact|Strike|Melee', s, re.I)) and not re.search(r'Death|Birth|Walk|Run|Burrow', an, re.I)
                breath = an.lower().startswith('spell') and bool(re.search(r'Breath|Beam|Loop|Flame|Fire|Weapon', s, re.I))
                if not (attack or named_attack or breath): continue
                if NOISE_SOUND.search(s): continue
                if re.search(r'_vox$|Vox|_VO$', s, re.I): continue
                if re.search(r'Impact|Hit', s + ' ' + nm, re.I) or re.search(r'End', an): role = 'impact'
                else: role = 'launch'
                if s not in S:
                    # data of the stock model itself; keep only explicit custom references as errors
                    if m in db.local['CModel']: add(role, [s], m + ':' + an, model=True)
                    continue
                add(role, [s], m + ':' + an, model=True)
            elif d.get('Type') == 'Actor' and p in db.sound_actors and an.lower().startswith('attack'):
                for s in sound_actor_sounds(db, p):
                    add(sound_role(p, s), [s], m + ':' + an, model=True)

        if suicide:
            # death explosion sound of a suicide unit is the impact of its suicide attack
            kills = [e for e in tree if e in db.d['CEffect']]
            deaths = set()
            for e in kills:
                dv = field(db, 'CEffect', e, 'Death')
                if dv == 'Explode': deaths.add(dv)
            for ch in (c for el in db.chain('CActor', ua)[:1] for c in el.findall('DeathArray')):
                if ch.get('index') in deaths and ch.get('SoundLink'):
                    add('impact', [ch.get('SoundLink')], ua)
            if not I and 'Suicide' in tree:
                # standard Suicide effect ends the attacking unit with its normal death sound
                normal = None
                for el in db.chain('CActor', ua):
                    ds = [ch for ch in el.findall('DeathArray') if ch.get('index') == 'Normal']
                    if ds and ds[-1].get('SoundLink') is not None:
                        normal = ds[-1].get('SoundLink'); break
                if normal:
                    normal = normal.replace('##unitName##', A[ua].get('unitName') or u)
                    if normal in S: add('impact', [normal], ua)

    beam = any(a in A and A[a] is not None and A[a].tag.startswith('CActorBeam') for a in related)
    return dict(weapon=w, units=sorted(units), L=L, I=I, ML=ML, MI=MI, invalid=invalid, actors=sorted(related),
                beam=beam, suicide=suicide, keys=sorted(keys), tree=tree)

def stock_pattern(db, w, units):
    """Pattern of a stock weapon: which roles resolve an existing sound."""
    r = analyse(db, w, units)
    l = bool(r['L'] or r['ML']); i = bool(r['I'] or r['MI'])
    return r, l, i

# ------------------------------------------------------------------ custom weapon judgement
def users_of(db, w):
    return list(db.users.get(w, []))

def sounds(r):
    return {s for key in ('L', 'I', 'ML', 'MI') for s, _ in r[key]}

def suggest(db, ref):
    """Closest existing stock sound ids for a misspelled reference (advisory only)."""
    S = db.d['CSound']
    m = re.match(r'^(.*?)_?(Attack|Weapon)?_?(Launch|Impact)(Ranged|Melee)?$', ref)
    cands = []
    if m:
        base = m.group(1).strip('_'); role = m.group(3)
        pref = sorted(s for s in S if s.startswith(base + '_') and role in s and 'Attack' in s)
        cands += pref[:4]
    for s in difflib.get_close_matches(ref, list(S), n=3, cutoff=0.82):
        if s not in cands: cands.append(s)
    return cands[:4]

SOUND_TAGS = ('LaunchAssets', 'ImpactMap', 'DamageMap', 'Sound', 'Layers', 'EventDataSound', 'ContainerAssets')

def inherited(db, w, units, r):
    """(b): the weapon's sound wiring comes unchanged from a stock parent whose pattern resolves >= 1 existing sound."""
    resolved = {s for s, _ in r['L'] + r['I']}
    if not resolved: return None
    for s, a in r['L'] + r['I']:
        if a not in db.local['CActor']: continue
        el = db.d['CActor'][a]
        if any(ch.tag in SOUND_TAGS for ch in el): return None
        anc = [e for e in db.chain('CActor', a)[1:] if db.is_stock('CActor', e.get('id'))]
        if not anc: return None
        if any(TRIGGER.findall(on.get('Terms') or '') for on in el.findall('On')): return None

    cands = []
    for el in db.chain('CWeapon', w)[1:]:
        sw = el.get('id')
        if db.is_stock('CWeapon', sw):
            cands.append(('weapon ' + sw, sw, users_of(db, sw))); break
    for u in units:
        for el in db.chain('CUnit', u)[1:]:
            su = el.get('id')
            if db.is_stock('CUnit', su):
                for pw in unit_weapons(db, su):
                    if db.is_stock('CWeapon', pw): cands.append(('unit %s weapon %s' % (su, pw), pw, [su]))
                break
    for label, pw, pu in cands:
        pr = analyse(db, pw, pu)
        ps = {s for s, _ in pr['L'] + pr['I']}
        if ps and resolved == ps:
            return label, ', '.join(sorted(ps)[:3])
    return None

def judge(db, w, notes):
    """-> list of (status, message) for one custom weapon."""
    units = users_of(db, w)
    r = analyse(db, w, units)
    tag = '%s weapon %s%s' % (RULE, w, ' (%s)' % ', '.join(units[:3]) if units else '')
    note = notes.get(w)
    L = {s for s, _ in r['L']}; I = {s for s, _ in r['I']}
    ML = {s for s, _ in r['ML']}; MI = {s for s, _ in r['MI']}
    hint = 'add "ATTACK_SOUND_OK: %s :: <reason>" to the design note' % w
    if r['invalid']:
        bad = []
        for role, s, a in sorted(set(r['invalid'])):
            sug = suggest(db, s)
            bad.append('%s sound id %s (referenced by %s)%s' % (role, s, a, '; existing stock ids: ' + ', '.join(sug) if sug else ''))
        return [('FAIL', '%s references a sound id that exists neither in this data nor in stock, so the attack is silent: %s'
                 % (tag, '; '.join(bad)))]
    if L and I:
        return [('PASS', '%s: launch %s, impact %s' % (tag, ', '.join(sorted(L)[:2]), ', '.join(sorted(I)[:2])))]
    inh = inherited(db, w, units, r) if (L or I) else None
    if inh:
        return [('PASS', '%s: sound wiring inherited unchanged from stock %s, which resolves %s' % (tag, inh[0], inh[1]))]
    model_dependent = (ML or MI) and ((not L and not I) or ((L or ML) and (I or MI)))
    if model_dependent:
        warn = ('WARN', '%s: attack sounds depend on model animation events (%s); model files are not extracted, so '
                'this cannot be verified statically' % (tag, ', '.join(sorted(ML | MI))))
        if note: return [('PASS', '%s: model animation event sounds accepted by design note :: %s' % (tag, note))]
        return [warn, ('FAIL', '%s: model-event attack sound needs a design note; %s' % (tag, hint))]
    if note:
        return [('PASS', '%s: accepted by design note ATTACK_SOUND_OK: %s :: %s' % (tag, w, note))]
    if not (L or I or ML or MI):
        return [('FAIL', '%s resolves no attack sound at all (no attack actor or sound actor plays a launch or impact sound for it)' % tag)]
    new_actors = [a for a in r['actors'] if a in db.local['CActor']]
    role = 'impact' if (L or ML) else 'launch'
    have = ', '.join(sorted(L | I | ML | MI))
    kind = 'its own attack actor %s' % ', '.join(new_actors[:3]) if new_actors else 'its wiring'
    return [('FAIL', '%s: %s has sound %s but no %s sound; add the missing sound or %s' % (tag, kind, have, role, hint))]

PLACEHOLDER_REASON = re.compile(r'^(<[^>]*>|tbd|todo|n/?a|none|-|\.\.\.|xxx|ok|intended|intentional|by design)\W*$', re.I)

def read_notes(texts):
    notes = {}
    for t in texts:
        for m in NOTE_RE.finditer(t or ''):
            why = m.group(2).strip()
            if why and not PLACEHOLDER_REASON.match(why): notes[m.group(1)] = why
    return notes

def custom_weapons(db):
    """Custom weapon ids. Stock weapons and overrides of stock weapons are not judged."""
    return [w for w in sorted(db.local['CWeapon']) if w not in db.stock['CWeapon']]

def check_files(files, note_texts=()):
    db = DB()
    # skip loading the stock table when the map or mod defines no weapons
    has_weapon = False
    for n, b in files.items():
        nn = n.replace('/', '\\')
        if nn.startswith('Base.SC2Data\\GameData\\') and nn.endswith('.xml'):
            if b'CWeapon' in (b if isinstance(b, bytes) else b.encode()): has_weapon = True
    if not has_weapon: return [('PASS', '%s no custom weapons' % RULE)]
    db.load_stock()
    errs = db.load_files(files)
    db.index()
    notes = read_notes(note_texts)
    rows = []
    ws = custom_weapons(db)
    if errs: rows.append(('FAIL', '%s GameData XML does not parse: %s' % (RULE, '; '.join(errs[:3]))))
    nf = 0
    for w in ws:
        res = judge(db, w, notes)
        rows += res
        nf += any(s == 'FAIL' for s, _ in res)
    if not ws: rows.append(('PASS', '%s no custom weapons' % RULE))
    elif not nf: rows.append(('PASS', '%s %d custom weapons checked, none silent' % (RULE, len(ws))))
    return rows

def load_path(path):
    sys.path.insert(0, os.path.join(ROOT, 'tools', 'lib'))
    from sc2forge import reader
    return reader.read_folder(path) if os.path.isdir(path) else reader.read_archive(path)

NOTE_FILES = ('Design_Brief.md', 'Design_Note.md')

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
    """run_all.py entry: custom weapons of a map (including an embedded mod) must not attack silently."""
    files = {k.replace('/', '\\'): v for k, v in c.files.items()}
    return check_files(files, notes_near(c.path, files))

def main():
    args = sys.argv[1:]
    extra = []
    while '--notes' in args:
        i = args.index('--notes')
        if i + 1 >= len(args): print('FAIL --notes needs a design note file'); sys.exit(2)
        with open(args[i + 1], encoding='utf-8') as fh: extra.append(fh.read())
        del args[i:i + 2]
    if not args: print(__doc__); sys.exit(2)
    files = load_path(args[0])
    rows = check_files(files, notes_near(args[0], files) + extra)
    for s, m in rows: print('%-4s %s' % (s, m))
    nf = sum(s == 'FAIL' for s, _ in rows)
    print('%d FAIL, %d WARN. Static only: does not prove the sounds are audible in game.' % (nf, sum(s == 'WARN' for s, _ in rows)))
    sys.exit(1 if nf else 0)

if __name__ == '__main__':
    main()
