"""GEN-AI-28: combat units with a limited lifetime that a custom AI spawns must receive their own attack orders."""
import collections, json, os, re, sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path: sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'lib'))
import checks_ai as AI  # noqa: E402

RULE = 'GEN-AI-28'
DATA = os.path.join(HERE, 'data', 'stock_timed_life.json')
TRUE = ('1', 'true')
ATTACK = re.compile(r'\b(?:AbilityCommand|AbilCmd)\s*\(\s*"(?:attack|attackwarp|scanmove|attackbuilding)"', re.I)
ORDER = re.compile(r'\b(?:UnitIssueOrder|UnitGroupIssueOrder|UnitIssueOrderWith|IssueOrder)\w*\s*\(')
BEHAVIOR_READ = re.compile(r'^(?:UnitBehaviorCount|UnitBehaviorDuration|UnitBehaviorDurationTotal|UnitBehaviorEnabled)$')
IGNORE_FIELDS = {'EditorCategories', 'EditorComment', 'EditorPrefix', 'Name', 'Tooltip', 'Description', 'InfoIcon',
                 'Icon', 'Button', 'CardLayouts', 'LeaderAlias', 'HotkeyAlias', 'SelectAlias', 'SubgroupAlias',
                 'ValidatorArray', 'Requirements', 'Requirement'}
_CACHE = {}


def _load(path):
    if path not in _CACHE:
        with open(path, encoding='utf-8') as fh: _CACHE[path] = json.load(fh)
    return _CACHE[path]


def category(tag):
    for p, c in (('CUnit', 'Unit'), ('CBehavior', 'Behavior'), ('CEffect', 'Effect'), ('CAbil', 'Abil'),
                 ('CWeapon', 'Weapon'), ('CUpgrade', 'Upgrade')):
        if tag.startswith(p): return c
    return None


def value(e):
    for k in ('value', 'Value', 'Link'):
        if e.get(k) is not None: return e.get(k)
    return None


def _stock_ids():
    if '__stock_ids' not in _CACHE:
        d = _load(os.path.join(HERE, '..', 'lib', 'sc2forge', 'data', 'sc2_catalog_refs.json'))
        _CACHE['__stock_ids'] = {c: set(d.get(k, [])) for c, k in (
            ('Unit', 'units'), ('Behavior', 'behaviors'), ('Effect', 'effects'),
            ('Abil', 'abilities'), ('Weapon', 'weapons'), ('Upgrade', 'upgrades'))}
    return _CACHE['__stock_ids']


class Catalog:
    def __init__(self, files, stock=None):
        self.db = {c: collections.OrderedDict() for c in ('Unit', 'Behavior', 'Effect', 'Abil', 'Weapon', 'Upgrade')}
        self.location = {}
        self.errors = []
        self.stock = stock if stock is not None else _load(DATA)
        for name in sorted(files):
            nn = name.replace('/', '\\').lower()
            if not nn.endswith('.xml'): continue
            raw = files[name]
            b = raw if isinstance(raw, bytes) else str(raw).encode('utf-8')
            standard = bool(re.search(r'(?:^|\\)(?:unit|behavior|effect|abil|weapon|upgrade)data\.xml$', nn))
            if not standard and '\\gamedata\\' not in '\\' + nn: continue
            try:
                root = ET.fromstring(b)
            except ET.ParseError as ex:
                if standard: self.errors.append((nn, '%s: cannot parse catalog XML (%s); fix the XML' % (name, ex)))
                continue
            if root.tag != 'Catalog': continue
            for e in root:
                c = category(e.tag); i = e.get('id')
                if c and i:
                    self.db[c].setdefault(i, []).append(e)
                    self.location[(c, i)] = name
        self._chains = {}

    def parent(self, c, i):
        p = None
        for e in self.db[c].get(i, []):
            if e.get('parent') is not None: p = e.get('parent')
        if not p and c in self.stock.get('parents', {}):
            p = self.stock['parents'][c].get(i)
        return p

    def chain(self, c, i, seen=None):
        """Ordered entries from the furthest local ancestor to the entry itself, plus the external ancestor."""
        key = (c, i)
        if seen is None and key in self._chains: return self._chains[key]
        seen = set() if seen is None else seen
        if not i or i in seen: return [], None
        seen.add(i)
        if i not in self.db[c]: return [], i
        p = self.parent(c, i)
        # The same id may override a stock object; keep that stock base as well.
        if self.is_stock(c, i):
            base, external = [], i
        else:
            base, external = self.chain(c, p, seen) if p else ([], None)
        out = (base + self.db[c][i], external)
        if len(seen) == 1 or key not in self._chains: self._chains[key] = out
        return out

    def is_stock(self, c, i):
        if i in self.stock.get('ids', {}).get(c, ()): return True
        if c == 'Behavior' and i in self.stock.get('timed_behaviors', {}): return True
        if self.stock is _load(DATA):
            return i in _stock_ids().get(c, ())
        return False

    def cls(self, c, i):
        es, ext = self.chain(c, i)
        for e in reversed(es):
            if e.tag != 'C' + c: return e.tag
        return self.stock.get('classes', {}).get(c, {}).get(ext or i, '')

    def field(self, c, i, name, default=None):
        es, ext = self.chain(c, i)
        out = self.stock.get('fields', {}).get(c, {}).get(ext, {}).get(name, default) if ext else default
        for e in es:
            for x in e.findall(name):
                out = value(x) if value(x) is not None else (x.attrib or default)
        return out

    def array(self, c, i, name):
        es, ext = self.chain(c, i)
        items = []
        if ext:
            items = list(self.stock.get('arrays', {}).get(c, {}).get(ext, {}).get(name, []))
        for e in es:
            for x in e.findall(name):
                idx = x.get('index'); v = value(x)
                removed = x.get('removed') in TRUE
                if idx is not None and idx.lstrip('-').isdigit() and int(idx) >= 0:
                    k = int(idx)
                    if removed:
                        if k < len(items): items.pop(k)
                    else:
                        while len(items) <= k: items.append('')
                        items[k] = v or ''
                elif idx is not None:
                    existing = next((n for n, item in enumerate(items) if item == idx), None)
                    if removed:
                        if existing is not None: items.pop(existing)
                    elif v:
                        if existing is not None: items[existing] = v
                        elif v not in items: items.append(v)
                elif removed:
                    if v in items: items.remove(v)
                elif v:
                    items.append(v)
        return [x for x in items if x]


def children(e):
    for x in e:
        if x.tag in IGNORE_FIELDS: continue
        yield x
        yield from children(x)


def refs(cat, c, i):
    es, _ = cat.chain(c, i)
    out = []
    for e in es:
        for x in children(e):
            if x.get('removed') in TRUE: continue
            for k, v in x.attrib.items():
                if k in ('id', 'parent') or (x.tag == 'EditorCategories'): continue
                out.append((x.tag, k, v))
    return out


def kills(cat, eid, seen=None):
    seen = set() if seen is None else seen
    if not eid or not isinstance(eid, str) or eid in seen: return False
    seen.add(eid)
    es, ext = cat.chain('Effect', eid)
    cls = cat.cls('Effect', eid)
    if not es:
        return eid in cat.stock.get('lethal_effects', ())
    # Follow only effects acting on the same target.
    if cls in ('CEffectSet', 'CEffectSwitch'):
        found = [x for x in refs(cat, 'Effect', eid)
                 if x[0] in ('EffectArray', 'CaseArray', 'CaseDefault') and x[1] in ('value', 'Effect')]
        if found: return any(kills(cat, v, seen) for _, _, v in found)
        return bool(ext and ext in cat.stock.get('lethal_effects', ()))
    if cls == 'CEffectDamage' or not cls:
        flag = eid in cat.stock.get('lethal_effects', ()) or bool(ext and ext in cat.stock.get('lethal_effects', ()))
        for e in es:
            for x in e.findall('Flags'):
                if x.get('index') == 'Kill': flag = x.get('value') in TRUE
        return flag
    return False


def timed_behavior(cat, bid):
    if not bid or not isinstance(bid, str): return False
    es, ext = cat.chain('Behavior', bid)
    stock_timed = cat.stock.get('timed_behaviors', {})
    if not es: return bid in stock_timed
    uncommandable = False
    for e in es:
        for x in e.iter('StateFlags'):
            if x.get('index') == 'Uncommandable': uncommandable = x.get('value') in TRUE
    # Invisible precursor objects cannot receive orders.
    if uncommandable: return False
    for name in ('ExpireEffect', 'FinalEffect'):
        v = cat.field('Behavior', bid, name)
        if v and kills(cat, v): return True
    local_end = any(x.tag == 'ExpireEffect' for e in es for x in e)
    if local_end: return False
    return bid in stock_timed or bool(ext and ext in stock_timed)


def applied(cat, eid, seen=None):
    """Timed-life behaviours applied to the spawned unit by its spawn effect."""
    seen = set() if seen is None else seen
    if not eid or not isinstance(eid, str) or eid in seen: return set()
    seen.add(eid)
    es, ext = cat.chain('Effect', eid)
    if not es:
        return set(cat.stock.get('spawn_effects', {}).get(eid, []))
    cls = cat.cls('Effect', eid)
    out = set()
    if cls == 'CEffectApplyBehavior':
        which = None
        beh = None
        for e in es:
            for x in e:
                if x.tag == 'WhichUnit': which = x.get('Value', x.get('value')) or ('Effect' if x.get('Effect') else None)
                if x.tag == 'Behavior': beh = value(x)
        # Spawn effects reach the created unit as their target by default or through Target.
        if which in ('Caster', 'Source', 'Effect'):
            return set()
        if beh is None:
            if ext and ext in cat.stock.get('apply_effects', {}):
                beh = cat.stock['apply_effects'][ext]
            elif eid in cat.db['Behavior']:
                beh = eid   # default id reference: the effect applies the behaviour of the same name
        if beh and timed_behavior(cat, beh): out.add(beh)
        return out
    fields = {
        'CEffectSet': (('EffectArray', 'value'),),
        'CEffectSwitch': (('CaseArray', 'Effect'), ('CaseDefault', 'value')),
        'CEffectCreatePersistent': (('InitialEffect', 'value'), ('PeriodicEffectArray', 'value'), ('FinalEffect', 'value')),
    }
    if cls in fields:
        if ext:
            out.update(b for b in cat.stock.get('spawn_effects', {}).get(ext, []) if timed_behavior(cat, b))
        for tag, attr, v in refs(cat, 'Effect', eid):
            if (tag, attr) in fields[cls]:
                if cat.cls('Effect', v) == 'CEffectCreateUnit': continue
                out.update(applied(cat, v, seen))
        return out
    if ext:
        out.update(cat.stock.get('spawn_effects', {}).get(ext, []))
    return out


def delayed(cat, eid, seen=None):
    """Spawn-effect behaviours, including timers that a spawn-stage behaviour applies when it ends."""
    seen = set() if seen is None else seen
    if not eid or eid in seen: return set()
    seen.add(eid)
    out = set(applied(cat, eid))
    # Trace intermediate spawn behaviours without treating arbitrary caster effects as spawned timers.
    es, _ = cat.chain('Effect', eid)
    if not es: return out
    cls = cat.cls('Effect', eid)
    if cls == 'CEffectApplyBehavior':
        beh = cat.field('Effect', eid, 'Behavior')
        if not beh and eid in cat.db['Behavior']: beh = eid
        if beh:
            which = cat.field('Effect', eid, 'WhichUnit')
            if not isinstance(which, dict) or which.get('Value', which.get('value')) not in ('Caster', 'Target', 'Source'):
                for n in ('InitialEffect', 'FinalEffect', 'ExpireEffect'):
                    nxt = cat.field('Behavior', beh, n)
                    if isinstance(nxt, str): out.update(delayed(cat, nxt, seen))
    elif cls in ('CEffectSet', 'CEffectSwitch', 'CEffectCreatePersistent'):
        for tag, attr, v in refs(cat, 'Effect', eid):
            if (tag, attr) in (('EffectArray', 'value'), ('CaseArray', 'Effect'), ('CaseDefault', 'value'),
                               ('InitialEffect', 'value'), ('PeriodicEffectArray', 'value'), ('FinalEffect', 'value')):
                out.update(delayed(cat, v, seen))
    return out


def calls(sc):
    out = []
    for m in re.finditer(r'\b(\w+)\s*\(', sc.m):
        a = m.end() - 1
        f = sc.owner(m.start())
        if not f: continue
        b = AI.match_close(sc.m, a)
        if b < 0: continue
        out.append((m.group(1), AI.args(sc.s[a + 1:b]), m.start(), f))
    return out


def string_bindings(sc):
    """String constants, variables and string arrays assigned literal ids."""
    binding = collections.defaultdict(set)
    declared = set(re.findall(r'\bstring(?:\s*\[[^\]\n]*\])?\s+(\w+)', sc.m))
    pat = re.compile(r'\b(\w+)(?:\s*\[[^\]\n]*\])?\s*=(?!=)\s*("[^"\n]*"|\w+)\s*;')
    pairs = [m.groups() for m in pat.finditer(sc.s) if m.group(1) in declared]
    for _ in range(3):
        for name, v in pairs:
            lit = AI.literal(v)
            if lit is not None: binding[name].add(lit)
            elif v in binding: binding[name].update(binding[v])
    return binding


def resolver(binding):
    def resolve(x):
        x = x.strip()
        lit = AI.literal(x)
        if lit is not None: return {lit}
        m = re.fullmatch(r'(\w+)(?:\s*\[[^\[\]]*\])?', x)
        return set(binding.get(m.group(1), ())) if m else set()
    return resolve


def producers(cat, sc, resolve):
    """unit -> spawning sources. Each source is (catalog category, id, script owner or None)."""
    out = collections.defaultdict(list)
    for eid in cat.db['Effect']:
        if cat.cls('Effect', eid) == 'CEffectCreateUnit':
            if precursor(cat, eid): continue
            u = cat.field('Effect', eid, 'SpawnUnit')
            if isinstance(u, str) and u: out[u].append(('Effect', eid, None))
    for c in ('Abil', 'Behavior'):
        for i in cat.db[c]:
            es, _ = cat.chain(c, i)
            cls = cat.cls(c, i)
            if c == 'Behavior' and cls != 'CBehaviorSpawn': continue
            for e in es:
                for x in e.findall('InfoArray') + e.findall('Info'):
                    if x.get('removed') in TRUE: continue
                    u = x.get('Unit')
                    if not u and x.find('Unit') is not None: u = value(x.find('Unit'))
                    if u: out[u].append((c, i, None))
                if c == 'Abil':
                    for x in e.findall('SpawnUnit'):
                        if value(x): out[value(x)].append((c, i, None))
    for name, a, pos, f in calls(sc):
        if name == 'UnitCreate' and len(a) >= 4:
            for u in resolve(a[1]):
                out[u].append(('Script', f['name'], sc.val(a[3])))
    return out


def precursor(cat, eid):
    es, _ = cat.chain('Effect', eid)
    flag = False
    for e in es:
        for x in e.findall('CreateFlags'):
            if x.get('index') == 'Precursor': flag = x.get('value') in TRUE
    return flag


def script_timers(cat, sc, resolve):
    """Timers that a script attaches directly to a newly created unit."""
    out = collections.defaultdict(set)
    byfunc = collections.defaultdict(list)
    for item in calls(sc): byfunc[item[3]['start']].append(item)
    for f in sc.funcs:
        events = [(pos, 'call', (name, a)) for name, a, pos, ff in byfunc.get(f['start'], [])]
        base = f['body_start'] + 1
        for m in re.finditer(r'\b(?:unit\s+)?(\w+)\s*=\s*UnitLastCreated\s*\(\s*\)\s*;', f['body']):
            events.append((base + m.start(), 'assign', m.group(1)))
        created = set(); aliases = {}
        for pos, kind, data in sorted(events, key=lambda x: x[0]):
            if kind == 'assign': aliases[data] = set(created); continue
            name, a = data
            if name == 'UnitCreate' and len(a) >= 4: created = set(resolve(a[1]))
            elif name in ('UnitBehaviorAdd', 'UnitBehaviorAddPlayer') and len(a) >= 2:
                target = a[0].strip()
                units = created if re.fullmatch(r'UnitLastCreated\s*\(\s*\)', target) else aliases.get(target, set())
                for b in resolve(a[1]):
                    if timed_behavior(cat, b):
                        for u in units: out[u].add(b)
    return out


def timed_units(cat, sc=None, resolve=None):
    """unit -> set of timed-life behaviours bound to it at spawn or by definition."""
    out = collections.defaultdict(set)
    for uid in cat.db['Unit']:
        for b in cat.array('Unit', uid, 'BehaviorArray'):
            if timed_behavior(cat, b): out[uid].add(b)
            # A spawn-stage behaviour can itself apply the lifetime timer when it ends.
            for n in ('InitialEffect', 'FinalEffect'):
                v = cat.field('Behavior', b, n)
                if isinstance(v, str): out[uid].update(delayed(cat, v))

    for eid in sorted(cat.db['Effect']):
        if cat.cls('Effect', eid) != 'CEffectCreateUnit' or precursor(cat, eid): continue
        u = cat.field('Effect', eid, 'SpawnUnit')
        se = cat.field('Effect', eid, 'SpawnEffect')
        if isinstance(u, str) and u and isinstance(se, str) and se:
            out[u].update(delayed(cat, se))

    for c in ('Abil', 'Behavior'):
        for i in cat.db[c]:
            es, _ = cat.chain(c, i)
            cls = cat.cls(c, i)
            if not (c == 'Behavior' and cls == 'CBehaviorSpawn' or
                    c == 'Abil' and cls in ('CAbilTrain', 'CAbilWarpTrain', 'CAbilMerge')): continue
            for e in es:
                for x in e.findall('InfoArray') + e.findall('Info'):
                    if x.get('removed') in TRUE: continue
                    u = x.get('Unit') or (value(x.find('Unit')) if x.find('Unit') is not None else None)
                    eff = x.get('Effect') or (value(x.find('Effect')) if x.find('Effect') is not None else None)
                    if u and eff: out[u].update(delayed(cat, eff))

    for up in cat.db['Upgrade']:
        es, _ = cat.chain('Upgrade', up)
        for e in es:
            for x in e.findall('EffectArray'):
                ref = (x.get('Reference') or '').split(',')
                if x.get('removed') in TRUE: continue
                if len(ref) >= 4 and ref[0] == 'Unit' and ref[2] == 'BehaviorArray':
                    b = x.get('Value', '')
                    if timed_behavior(cat, b): out[ref[1]].add(b)

    if sc is not None:
        for u, bs in script_timers(cat, sc, resolve).items(): out[u].update(bs)
    return {u: bs for u, bs in out.items() if bs}


def unit_kind(cat, uid):
    facts = _load(os.path.join(HERE, '..', 'lib', 'sc2forge', 'data', 'unit_facts.json'))['units']
    es, ext = cat.chain('Unit', uid)
    f = facts.get(ext or uid, {}) if (ext or uid in facts) else {}
    structure = bool(f.get('structure'))
    worker = bool(f.get('worker'))
    for e in es:
        for x in e.findall('Attributes'):
            if x.get('index') == 'Structure': structure = x.get('value') in TRUE
    weapons = cat.array('Unit', uid, 'WeaponArray')
    if structure: return 'structure'
    if worker and not weapons: return 'worker'
    if f and not f.get('attack') and not weapons: return 'noncombat'
    # A standalone unit that defines no weapon and inherits none cannot attack.
    if es and not f:
        known_stock = bool(ext and cat.is_stock('Unit', ext))
        if not known_stock and not weapons: return 'noncombat'
    return 'combat'


def ai_sources(uid, sources, manifest):
    prods = sources.get(uid, [])
    players = manifest.get('players') or []
    humans = {str(p.get('id')) for p in players if p.get('control') in ('user', 'human')}
    kept = []
    for c, i, owner in prods:
        if c == 'Script' and owner is not None and (str(owner) == '0' or str(owner) in humans):
            continue
        kept.append((c, i, owner))
    return kept


def attacks(text):
    return bool(ATTACK.search(text)) and bool(ORDER.search(text))


def graph(sc):
    funcs = {}
    for f in sc.funcs:
        funcs.setdefault(f['name'], []).append(f)
    g = collections.defaultdict(set)
    for f in sc.funcs:
        mask = sc.m[f['body_start'] + 1:f['end']]
        for n in re.findall(r'\b(\w+)\s*\(', mask):
            if n in funcs and n != f['name']: g[f['name']].add(n)
    return funcs, g


def comparisons(cond, resolve):
    """Ids compared with unit type or behaviour event, with the comparison operator."""
    out = []
    # Type/behaviour on either side of == or !=.
    left = r'(?:\w+(?:\s*\[[^\[\]]*\])?|UnitGetType\s*\([^()]*\)|EventUnitBehavior\s*\([^()]*\))'
    right = r'(?:"[^"\n]*"|\w+(?:\s*\[[^\[\]]*\])?)'
    for m in re.finditer(r'(' + left + r')\s*(==|!=)\s*(' + right + r')', cond):
        a, op, b = m.groups()
        for v in resolve(b):
            out.append((v, op, a))
        la = AI.literal(a)
        if la is not None:
            out.append((la, op, b))
    return out


def handled(sc, uid, behaviors, pre=None):
    """Whether the script selects this unit or its timed-life behaviour and connects that selection to an attack."""
    pre = pre or prepare(sc)
    funcs, g, _, resolve, call_list, attackers = pre

    # function -> positive detection; a guard that excludes the unit is not a positive handler.
    detected = collections.defaultdict(set)
    def bool_selectors(f):
        return f['type'] == 'bool'

    # Behaviour reads.
    for name, a, pos, f in call_list:
        if len(a) >= 2 and BEHAVIOR_READ.match(name) and resolve(a[1]) & set(behaviors):
            detected[f['name']].add('behavior')
        elif name == 'UnitGroup' and a and resolve(a[0]) & {uid}:
            detected[f['name']].add('type')

    # Dedicated behaviour-change triggers.
    for f in sc.funcs:
        body = f['body']
        for m in re.finditer(r'\bTriggerAddEventUnitBehaviorChange\s*\(', body):
            a0 = f['body_start'] + 1 + m.end() - 1
            b0 = AI.match_close(sc.m, a0)
            a = AI.args(sc.s[a0 + 1:b0])
            if len(a) < 3 or not (resolve(a[2]) & set(behaviors)): continue
            t = a[0].strip()
            direct = re.fullmatch(r'TriggerCreate\s*\(\s*"(\w+)"\s*\)', t)
            handlers = [direct.group(1)] if direct else []
            if not direct:
                before = sc.s[:a0]
                for mt in re.finditer(re.escape(t) + r'\s*=\s*TriggerCreate\s*\(\s*"(\w+)"\s*\)', before):
                    handlers = [mt.group(1)]
            for h in handlers:
                detected[h].add('behavior')

    # Unit-type lists and event-behaviour comparisons.
    for f in sc.funcs:
        body = f['body']
        typevars = set(re.findall(r'\b(\w+)\s*=\s*UnitGetType\s*\(', body))
        behvars = set(re.findall(r'\b(\w+)\s*=\s*EventUnitBehavior\s*\(', body))
        for v, op, other in comparisons(body, resolve):
            other = other.strip()
            base = other.split('[')[0].strip()
            if v == uid and (other.startswith('UnitGetType') or base in typevars):
                detected[f['name']].add('type' if op == '==' else 'other-type')
            elif v in behaviors and (other.startswith('EventUnitBehavior') or base in behvars):
                detected[f['name']].add('behavior')
            elif v == uid and op == '==':
                # A string parameter may carry a unit type.
                params = re.findall(r'\bstring\s+(\w+)', f['args'])
                if base in params: detected[f['name']].add('type')

        # Immediate attack after creating this unit.
        creating = [resolve(a[1]) for name, a, _, ff in call_list
                    if ff is f and name == 'UnitCreate' and len(a) >= 2]
        if any(uid in s for s in creating):
            last = set(re.findall(r'\b(\w+)\s*=\s*UnitLastCreated(?:Group)?\s*\(\s*\)', body))
            direct_last = set()
            if attacks(body):
                for name, a, _, ff in call_list:
                    if ff is f and ORDER.match(name + '(') and a:
                        target = a[0].strip()
                        if target in last or re.fullmatch(r'UnitLastCreated(?:Group)?\s*\(\s*\)', target):
                            direct_last.add(target)
            if direct_last and len(creating) == 1:
                detected[f['name']].add('spawn')

    # Boolean helper predicates carry their selection to their callers.
    for _ in range(len(funcs)):
        changed = False
        for caller, callees in g.items():
            for callee in callees:
                if callee in detected and detected[callee] & {'behavior', 'type'}:
                    if any(bool_selectors(f) for f in funcs.get(callee, [])):
                        before = len(detected[caller])
                        detected[caller].update(detected[callee] & {'behavior', 'type'})
                        if len(detected[caller]) != before: changed = True
        if not changed: break

    for fn, kinds in detected.items():
        if not kinds & {'behavior', 'type', 'spawn'}: continue
        for f in funcs.get(fn, []):
            if fn in attackers:
                if fn in pre_excluded(f, detected, uid, behaviors, resolve):
                    continue
                return True
    return False


def pre_excluded(f, detected, uid, behaviors, resolve):
    """Functions that only skip matching units while the normal army attacks are not dedicated handlers."""
    body = f['body']
    # Identify guards: if (<timed>) { continue/return; }
    # Remove those guard statements; if no other selection remains, the function only excludes the unit.
    fs = AI.Script('void __tmp () {' + body + '}')
    remaining = list(body)
    removed = False
    for c in fs.conditions():
        cond = c['cond']
        relevant = any(('"%s"' % x) in cond for x in set(behaviors) | {uid})
        relevant = relevant or any(re.search(r'\b' + re.escape(n) + r'\s*\(', cond) for n in detected
                                   if n != f['name'] and detected[n] & {'behavior', 'type'})
        if not relevant: continue
        inner = c['body'].strip()
        if re.fullmatch(r'(?:continue|return(?:\s+(?:true|false))?\s*);', inner):
            start = c['pos']
            end = c['end']
            # The wrapped source starts with 'void __tmp () {'.
            off = len('void __tmp () {')
            a, b = max(0, start - off), min(len(body), end - off)
            for k in range(a, b): remaining[k] = ' '
            removed = True
    if not removed: return set()
    rest = ''.join(remaining)
    still = any(('"%s"' % x) in rest for x in set(behaviors) | {uid})
    still = still or any(re.search(r'\b' + re.escape(n) + r'\s*\(', rest) for n in detected
                          if n != f['name'] and detected[n] & {'behavior', 'type'})
    # Indirect aliases or lists still in the rest count conservatively.
    if not still:
        for name, _ in _bindings_for(resolve, uid, behaviors):
            if re.search(r'\b' + re.escape(name) + r'\b', rest): still = True
    return set() if still else {f['name']}


def _bindings_for(resolve, uid, behaviors):
    return [(n, v) for n, v in getattr(resolve, 'binding', {}).items() if v & (set(behaviors) | {uid})]


def prepare(sc):
    funcs, g = graph(sc)
    binding = string_bindings(sc)
    resolve = resolver(binding)
    resolve.binding = binding
    direct = set()
    for f in sc.funcs:
        if attacks(f['body']):
            direct.add(f['name'])
    # An order may be built in one function and issued by a helper, or the reverse.
    builders = {f['name'] for f in sc.funcs if ATTACK.search(f['body']) and f['type'] == 'order'}
    issuers = {f['name'] for f in sc.funcs if ORDER.search(f['body'])}
    for f in sc.funcs:
        if f['name'] in builders:
            for caller, callees in g.items():
                if f['name'] in callees and (caller in issuers or g.get(caller, set()) & issuers):
                    direct.add(caller)
        elif ATTACK.search(f['body']) and g.get(f['name'], set()) & issuers:
            direct.add(f['name'])
    attackers = set(direct)
    # Follow up to three helper calls from the selecting function to the attack order.
    for _ in range(3):
        add = {caller for caller, callees in g.items() if callees & attackers}
        attackers.update(add)
    return funcs, g, binding, resolve, calls(sc), attackers


def specific_notes(c, path=None):
    import checks_command_cards as CCC
    files = getattr(c, 'files', {}) or {}
    p = path or getattr(c, 'path', None)
    if p:
        return CCC.notes_for(p, files)
    return '\n'.join((b.decode('utf-8', 'replace') if isinstance(b, bytes) else str(b))
                     for n, b in files.items() if n.replace('/', '\\').split('\\')[-1] in ('Design_Brief.md', 'Design_Note.md'))


def analyze(files, scripts, manifest=None, notes='', stock=None):
    import checks_ai_lessons as L
    manifest = manifest or {}
    script = '\n'.join(scripts)
    sc = AI.Script(script)
    cat = Catalog(files, stock=stock)
    players = manifest.get('players') or []
    ai_code = any(L.is_ai_name(f['name']) for f in sc.funcs)
    custom = [p for p in players if p.get('control') == 'computer' and p.get('ai') not in (None, '', 'melee')]
    if not (ai_code or custom): return []
    # Human-only maps are outside this rule even if unused helper code remains.
    if players and not any(p.get('control') == 'computer' for p in players):
        return []

    rows = [('FAIL', RULE + ' ' + msg) for _, msg in cat.errors]
    binding = string_bindings(sc)
    resolve = resolver(binding)
    units = timed_units(cat, sc, resolve)
    sources = producers(cat, sc, resolve)

    if not units: return rows
    pre = prepare(sc)
    ov = {}
    for m in re.finditer(r'^\s*(?:[-*]\s*)?AI_TIMED_LIFE_OK:\s*(\S+)\s*::\s*(\S.*?)\s*$', notes or '', re.M):
        subject, reason = m.groups()
        if subject.lower() not in ('*', 'all') and len(re.findall(r'[A-Za-z]+', reason)) >= 3:
            ov[subject] = reason

    for uid in sorted(units):
        bs = sorted(units[uid])
        if unit_kind(cat, uid) != 'combat': continue
        if not ai_sources(uid, sources, manifest): continue
        if handled(sc, uid, bs, pre=pre): continue
        where = cat.location.get(('Unit', uid)) or next((cat.location[('Behavior', b)] for b in bs if ('Behavior', b) in cat.location), 'UnitData.xml')
        if uid in ov:
            rows.append(('PASS', '%s %s: %s accepted by design note AI_TIMED_LIFE_OK :: %s' % (RULE, where, uid, ov[uid])))
            continue
        rows.append(('FAIL', '%s %s: unit %s has timed-life behaviour %s and can be spawned by the AI, but the AI script has no '
                     'behaviour check or unit-type selection for it connected to an attack order. On creation, order this AI unit '
                     'to attack the nearest suitable enemy, exclude it from rally, waves and defense, and re-order it when idle; '
                     'document a specific exception as AI_TIMED_LIFE_OK: %s :: <concrete reason>'
                     % (RULE, where, uid, ', '.join(bs), uid)))
    return rows


def check_map(c):
    try:
        files = getattr(c, 'files', {}) or {}
        rows = analyze(files, AI.context_scripts(c), getattr(c, 'manifest', {}) or {}, specific_notes(c))
    except Exception as ex:
        rows = [('FAIL', '%s timed-life AI check could not read the map: %s; fix the data or script' % (RULE, ex))]
    return rows or [('PASS', 'no unhandled timed-life combat unit spawned by a custom AI found')]


def mod_findings(files, path):
    import types
    try:
        c = types.SimpleNamespace(files=files, script='', manifest={}, dir=os.path.dirname(os.path.abspath(path)), path=path)
        rows = analyze(files, AI.context_scripts(c), {}, specific_notes(c, path))
    except Exception as ex:
        rows = [('FAIL', '%s timed-life AI check could not read the mod: %s; fix the data or script' % (RULE, ex))]
    return rows


if __name__ == '__main__':
    print(__doc__)
    sys.exit(2)
