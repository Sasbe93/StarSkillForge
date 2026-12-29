"""Custom supply displays (GEN-SUPPLY-01) and actors after custom morphs or builds (GEN-MORPH-01).
Static only; a pass does not prove the behaviour in game."""
import copy, functools, gzip, html, json, os, re
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
ABILITY_TAGS = ('CAbilMorph', 'CAbilMorphPlacement', 'CAbilBuild')


def decode(b):
    return b.decode('utf-8-sig', 'replace') if isinstance(b, (bytes, bytearray)) else str(b)


@functools.lru_cache(maxsize=1)
def stock():
    with gzip.open(os.path.join(HERE, 'data', 'stock_morph_actors.json.gz'), 'rt', encoding='utf-8') as f:
        data = json.load(f)
    with open(os.path.join(ROOT, 'tools', 'lib', 'sc2forge', 'data', 'unit_facts.json'), encoding='utf-8') as f:
        data['units'] = json.load(f)['units']
    with open(os.path.join(ROOT, 'tools', 'lib', 'sc2forge', 'data', 'sc2_catalog_refs.json'), encoding='utf-8') as f:
        data['ability_ids'] = set(json.load(f)['abilities'])
    return data


def exceptions(notes, key):
    out = {}
    for line in notes.splitlines():
        m = re.match(r'[ \t]*(?:[-*][ \t]+)?([A-Z_]+):[ \t]*(\S+)[ \t]*::[ \t]*(\S.*)$', line)
        if m and m.group(1) == key and len(m.group(3).strip()) >= 10:
            out[m.group(2)] = m.group(3).strip()
    return out


def notes_for(path, files):
    import checks_unit_content as C
    return C.notes_for(path, files)


def local_catalog(files):
    cats = {'actor': {}, 'abil': {}, 'unit': {}, 'other': []}
    for name in sorted(files):
        n = name.replace('\\', '/').lower()
        if not n.endswith('.xml') or '/gamedata/' not in '/' + n:
            continue
        try:
            root = ET.fromstring(files[name])
        except ET.ParseError:
            continue  # existing checks report malformed XML
        for e in root:
            i = e.get('id')
            if not i:
                continue
            fam = None
            if e.tag == 'CActorUnit':
                fam = 'actor'
            elif e.tag in ABILITY_TAGS:
                fam = 'abil'
            elif e.tag == 'CUnit':
                fam = 'unit'
            elif e.tag.startswith('CActor'):
                cats['other'].append(e)
            if fam:
                d = cats[fam].setdefault(i, dict(tag=e.tag, parent=None, attrs={}, children=[]))
                if e.get('parent'):
                    d['parent'] = e.get('parent')
                d['attrs'].update(e.attrib)
                d['children'].extend(list(e))
    return cats


def chain(cat, i):
    out = []
    seen = set()
    while i in cat and i not in seen and len(out) < 40:
        seen.add(i)
        out.append(i)
        i = cat[i]['parent']
    return list(reversed(out)), i


def resolve(text, actor):
    unit = actor.get('unit') or actor['id']
    return (text or '').replace('##unitName##', unit).replace('##id##', actor['id'])


def merge_info(info, c):
    kind = c.tag
    idx = c.get('index')
    pos = None
    if idx is not None:
        pos = next((n for n, x in enumerate(info) if x[0] == kind and x[1] == idx), None)
    unit = c.get('Unit')
    if c.get('removed') == '1':
        if pos is not None:
            info[pos][2] = ''
        return
    if pos is not None:
        if unit is not None:
            info[pos][2] = unit
    else:
        n = str(sum(1 for x in info if x[0] == kind)) if idx is None else idx
        info.append([kind, n, unit or ''])


class Actors:
    def __init__(self, files, cats):
        data = stock()
        self.name = 'multiplayer'
        for n, b in files.items():
            if n.replace('\\', '/').lower() == 'documentinfo':
                doc = decode(b).lower().replace('\\', '/')
                if 'campaigns/liberty' in doc and 'voidmulti' not in doc:
                    self.name = 'liberty_campaign'
        self.cats = cats
        self.cache = {}
        self.base = {}
        self.pools = {}

    def stacks(self):
        other = 'liberty_campaign' if self.name == 'multiplayer' else 'multiplayer'
        return [stock()['stacks'][self.name], stock()['stacks'][other]]

    def stock_actor(self, aid):
        if aid in self.base:
            return self.base[aid]
        out = None
        for st in self.stacks():
            row = st['actors'].get(aid)
            if row is not None:
                unit, default, pool, n = row
                ev = {int(k): [v[0], v[1], ''] for k, v in st['events'][pool].items()}
                out = dict(id=aid, unit=unit, default=bool(default), ev=ev, n=n)
                break
        self.base[aid] = out
        return out

    def get(self, aid, seen=()):
        if not aid or aid in seen:
            return None
        if aid in self.cache:
            return self.cache[aid]
        loc = self.cats['actor'].get(aid)
        base = self.stock_actor(aid)
        if loc is None:
            return base
        if base is not None and not loc['parent']:
            a = copy.deepcopy(base)
        elif loc['parent']:
            p = self.get(loc['parent'], seen + (aid,))
            a = copy.deepcopy(p) if p else dict(id=aid, unit='', default=False, ev={}, n=0)
            if p and not p['default']:
                for e in a['ev'].values():
                    e[0] = resolve(e[0], p)
            a['id'] = aid
            a['default'] = loc['attrs'].get('default') == '1'
        else:
            a = dict(id=aid, unit='', default=loc['attrs'].get('default') == '1', ev={}, n=0)
        if loc['attrs'].get('unitName'):
            a['unit'] = loc['attrs']['unitName']
        for c in loc['children']:
            if c.tag != 'On':
                continue
            idx = c.get('index')
            if idx is not None and idx.isdigit():
                k = int(idx)
                a['n'] = max(a['n'], k + 1)
            else:
                k = a['n']
                a['n'] += 1
            if c.get('removed') == '1':
                a['ev'].pop(k, None)
                continue
            e = list(a['ev'].get(k, ['', '', '']))
            for j, attr in enumerate(('Terms', 'Send', 'Target')):
                if c.get(attr) is not None:
                    e[j] = c.get(attr)
            a['ev'][k] = e
        self.cache[aid] = a
        return a

    def all(self):
        ids = set()
        for st in self.stacks():
            ids.update(st['actors'])
        ids.update(self.cats['actor'])
        return [a for a in (self.get(i) for i in sorted(ids)) if a and not a['default']]


def stock_ability(ac, aid):
    for st in ac.stacks():
        if aid in st['abilities']:
            return st['abilities'][aid]
    return None


def effective_ability(ac, aid):
    ids, root = chain(ac.cats['abil'], aid)
    st = stock_ability(ac, root) if root else None
    d = dict(birth=False, produce=False, key=None, info=[])
    if st:
        d = copy.deepcopy(dict(birth=bool(st.get('birth')), produce=bool(st.get('produce')),
                               key=st.get('key'), info=st.get('info', [])))
    for i in ids:
        loc = ac.cats['abil'][i]
        own = stock_ability(ac, i)
        if own and i != root:
            d = copy.deepcopy(dict(birth=bool(own.get('birth')), produce=bool(own.get('produce')),
                                   key=own.get('key'), info=own.get('info', [])))
        for c in loc['children']:
            if c.tag == 'Flags' and c.get('index') in ('Birth', 'Produce'):
                d[c.get('index').lower()] = c.get('value') == '1'
            elif c.tag == 'ActorKey':
                d['key'] = c.get('value')
            elif c.tag in ('InfoArray', 'InfoArrayUnmorph'):
                merge_info(d['info'], c)
    d['key'] = (d.get('key') or aid).replace('##id##', aid)
    d['tag'] = ac.cats['abil'][aid]['tag']
    return d


def ability_users(cats):
    facts = stock()['units']
    local = cats['unit']
    cache = {}

    def abilities(u, seen=()):
        if u in cache:
            return cache[u]
        if u in seen:
            return set()
        d = local.get(u)
        if d is None:
            out = set((facts.get(u) or {}).get('morph', []))
        else:
            parent = d['parent']
            if parent:
                base = abilities(parent, seen + (u,))
            elif u in facts:
                base = set(facts[u].get('morph', []))
            else:
                base = set()
            out = set(base)
            for c in d['children']:
                if c.tag == 'AbilArray' and c.get('Link'):
                    if c.get('removed') == '1':
                        out.discard(c.get('Link'))
                    else:
                        out.add(c.get('Link'))
        cache[u] = out
        return out

    users = {}
    wanted = set(cats['abil'])
    for u in set(facts) | set(local):
        for a in abilities(u):
            if a in wanted:
                users.setdefault(a, set()).add(u)
    return users


def conditions(parts, ctx):
    """True, False or None (unknown condition)."""
    result = True
    for p in parts:
        neg = p.startswith('!')
        p = p[1:].strip() if neg else p
        w = p.split()
        if len(w) == 2 and w[0] == 'MorphTo':
            v = w[1] in (ctx['target'], '*')
        elif len(w) == 2 and w[0] == 'MorphFrom':
            if ctx.get('source') is None:
                result = None if result is True else result
                continue
            v = w[1] in (ctx['source'], '*')
        elif len(w) == 2 and w[0] == 'AbilKey':
            v = w[1] == ctx['key']
        else:
            result = None if result is True else result
            continue
        if neg:
            v = not v
        if not v:
            return False
    return result


def event_match(terms, ctx):
    parts = [p.strip() for p in (terms or '').split(';') if p.strip()]
    if not parts:
        return False
    head = parts[0].split('.')
    target = ctx['target']
    hit = False
    if head[0] in ('UnitBirth', 'UnitCreation') and len(head) >= 2:
        if head[1] in (target, '*'):
            suffix = head[2] if len(head) > 2 else ''
            if head[0] == 'UnitCreation':
                hit = True
            elif ctx['build']:
                hit = suffix in ('', '*', 'Built', 'Normal')
            else:
                hit = bool(ctx['birth']) and suffix in ('', '*', 'Morphed')
    elif head[0] == 'UnitConstruction' and len(head) >= 3 and ctx['build']:
        hit = head[1] in (target, '*') and head[2] in ('Start', 'Finish', '*')
    elif head[0] in ('AbilMorph', 'AbilMorphPlacement') and len(head) >= 3 and not ctx['build']:
        hit = head[1] in (ctx['ability'], '*') and head[2] in ('Start', 'Finish', '*', 'SectionStart', 'SectionFinish')
    elif head[0] == 'AbilBuild' and len(head) >= 3 and ctx['build']:
        hit = head[1] in (ctx['ability'], '*') and head[2] not in ('Cancel', 'Stop')
    elif head[0] == 'Abil' and len(head) >= 3:
        hit = head[1] == ctx['ability'] and head[2] in ('Start', 'Finish', 'Execute', 'EffectStart', 'EffectFinish')
    if not hit:
        return False
    return conditions(parts[1:], ctx)


def birth_serves(actor, unit):
    if not unit:
        return False
    for terms, send, dest in actor['ev'].values():
        if send.strip() != 'Create' or dest:
            continue
        h = resolve(terms, actor).split(';')[0].strip().split('.')
        if len(h) >= 2 and h[0] in ('UnitBirth', 'UnitConstruction') and h[1] == unit:
            return True
    return False


def morph_findings(files, notes=''):
    cats = local_catalog(files)
    if not cats['abil']:
        return []
    ac = Actors(files, cats)
    allowed = exceptions(notes, 'MORPH_ACTOR_OK')

    # Resolve only actor candidates: every custom actor and stock actors whose events name a relevant target.
    requests = []
    data = stock()
    for aid, loc in sorted(cats['abil'].items()):
        d = effective_ability(ac, aid)
        st = stock_ability(ac, aid)
        is_stock = st is not None or aid in data['ability_ids']
        targets = [x[2] for x in d['info'] if x[2]]
        if is_stock:
            written = set()
            for c in loc['children']:
                if c.tag in ('InfoArray', 'InfoArrayUnmorph') and c.get('Unit') and c.get('removed') != '1':
                    u = c.get('Unit')
                    old = [x[2] for x in (st or {}).get('info', [])]
                    if u not in old:
                        written.add(u)
            disabled_birth = bool(st and st.get('birth') and not d['birth'])
            targets = [u for u in targets if disabled_birth or u in written]
        for u in dict.fromkeys(targets):
            requests.append((aid, u, d))
    if not requests:
        return []

    # Index actors by the identifiers in their creation events.
    actors = []
    # Prefer the selected stack.
    selected = {}
    for st in reversed(ac.stacks()):
        for i in st['actors']:
            selected[i] = True
    for i in cats['actor']:
        selected[i] = True

    users = ability_users(cats)
    out = []
    # Index by literal identifier so that each request inspects only relevant actors.
    index = {}
    generic = set()
    resolved = {}

    def events(a):
        key = a['id']
        if key not in resolved:
            resolved[key] = [(resolve(t, a), s.strip(), dest) for t, s, dest in a['ev'].values()
                             if s.strip() in ('Create', 'Destroy') and not dest]
        return resolved[key]

    for i in sorted(selected):
        a = ac.get(i)
        if not a or a['default']:
            continue
        actors.append(a)
        words = set()
        for t, s, _ in events(a):
            if s == 'Create':
                words.update(re.findall(r'[A-Za-z_]\w*', t))
                h = t.split(';')[0].strip()
                if h.startswith(('AbilMorph.*.', 'AbilMorphPlacement.*.', 'AbilBuild.*.')):
                    generic.add(i)
        if a['unit']:
            words.add(a['unit'])
        for w in words:
            index.setdefault(w, set()).add(i)
    by_id = {a['id']: a for a in actors}

    external = []
    for other in cats['other']:
        for c in other.findall('On'):
            w = (c.get('Send') or '').split()
            if len(w) == 2 and w[0] == 'Create':
                external.append((c.get('Terms') or '', w[1]))
    for aid, loc in cats['actor'].items():
        for c in loc['children']:
            if c.tag == 'On':
                w = (c.get('Send') or '').split()
                if len(w) == 2 and w[0] == 'Create':
                    external.append((c.get('Terms') or '', w[1]))

    for aid, target, d in requests:
        build = d['tag'] == 'CAbilBuild'
        candidates = set(generic) | index.get(target, set()) | index.get(aid, set())
        sources = sorted(users.get(aid, ())) if not build else []
        stages = [x[2] for x in d['info'] if x[0] == 'InfoArray' and x[2]]
        # Multi-stage morphs pass through the preceding stage.
        if not build and target in stages:
            pos = stages.index(target)
            if pos > 0:
                sources = [stages[pos - 1]]
        source_list = sources or [None]
        failures = []
        uncertain = []
        birth_only = False
        for source in source_list:
            ctx = dict(target=target, source=source, ability=aid, key=d['key'], birth=d['birth'], build=build)
            good = False
            unknown = False
            cand = set(candidates)
            if source:
                cand.update(i for i in index.get(source, ()) if (by_id[i]['unit'] == source or birth_serves(by_id[i], source))
                            and birth_serves(by_id[i], target))
            for i in sorted(cand):
                a = by_id.get(i)
                if not a:
                    continue
                destroyed = False
                for t, s, _ in events(a):
                    if s == 'Create':
                        m = event_match(t, ctx)
                        if m is True:
                            # A generic wildcard must still refer to this target or to a specific ability.
                            h = t.split(';')[0].strip().split('.')
                            if h[0] in ('AbilMorph', 'AbilMorphPlacement') and h[1] == '*' and 'MorphTo' not in t:
                                if a['unit'] != target:
                                    continue
                            good = True
                        elif m is None:
                            unknown = True
                        elif not d['birth'] and not build and t.split(';')[0].strip().startswith('UnitBirth.' + target):
                            birth_only = True
                    elif s == 'Destroy' and not build:
                        if event_match(t, ctx) is True:
                            destroyed = True
                # Burrow-like morphs keep the source unit's shared actor.
                if not good and not build and source and not d['produce'] and not destroyed:
                    if (a['unit'] == source or birth_serves(a, source)) and birth_serves(a, target):
                        good = True
                if good:
                    # Destroying the same actor on the same morph leaves the unit without this actor.
                    if destroyed:
                        starts = [t for t, s, _ in events(a) if s == 'Create' and event_match(t, ctx) is True]
                        finishes_destroy = any(s == 'Destroy' and '.Finish' in t.split(';')[0] and event_match(t, ctx) is True
                                               for t, s, _ in events(a))
                        if finishes_destroy and starts and all('.Finish' not in t.split(';')[0] for t in starts):
                            good = False
                            continue
                    break
            if not good:
                for t, created in external:
                    a = by_id.get(created)
                    if a and (a['unit'] == target or birth_serves(a, target)) and event_match(t, ctx) is True:
                        good = True
                        break
            if not good:
                (uncertain if unknown else failures).append(source)

        if not failures and not uncertain:
            continue
        level = 'FAIL' if failures else 'WARN'
        why = ''
        if birth_only:
            why = '; its UnitBirth event is not triggered because the morph ability does not set Flags Birth=1'
        src = [s for s in (failures or uncertain) if s]
        suffix = (' (from %s)' % ', '.join(src[:4])) if src else ''
        kind = 'build' if build else 'morph'
        key = aid + '/' + target
        reason = allowed.get(key) or allowed.get(aid)
        if reason:
            out.append(('PASS', 'GEN-MORPH-01 %s -> %s: documented exception :: %s' % (aid, target, reason)))
            continue
        if level == 'WARN':
            msg = ('GEN-MORPH-01 %s ability %s -> %s%s has only conditional actor creation events%s; verify in game or wire an unconditional Create event'
                   % (kind, aid, target, suffix, why))
        else:
            fix = ('add <On Terms="UnitConstruction.%s.Start" Send="Create"/> or UnitBirth.%s' % (target, target)
                   if build else
                   'add <On Terms="AbilMorph.%s.Finish; MorphTo %s" Send="Create"/>, or set the morph flag Birth=1 and provide UnitBirth.%s'
                   % (aid, target, target))
            msg = ('GEN-MORPH-01 %s ability %s -> %s%s: no unit actor has a matching Create event%s, so the result can be invisible; %s; '
                   'or document MORPH_ACTOR_OK: %s :: <reason>' % (kind, aid, target, suffix, why, fix, key))
        out.append((level, msg))
    return out


# ------------------------------------------------------------------ supply displays
TOKEN = re.compile(r'"(?:\\.|[^"\\\n])*"|[A-Za-z_]\w*|\d+(?:\.\d+)?|\+\+|--|\+=|-=|\*=|/=|==|!=|<=|>=|&&|\|\||\S')
RAW = 'raw'
LIMIT = 'limit'
UI_SINK = re.compile(
    r'^(?:DialogControl(?:SetProperty|SetText|Create|CreateLabel)\w*|UIDisplayMessage|UIShowText\w*|UISetAlertText|'
    r'UIAlert\w*|TextTag(?:Create|SetText)|Leaderboard\w*|TimerWindowSet\w*|ObjectiveSet\w*|TransmissionSend\w*|'
    r'Story\w*Set\w*|UISet\w*Text|libNtve_gf_(?:Display\w*|Show\w*Message\w*|CreateDialog\w*))$', re.I)
MIN_FUNCS = {'MinI', 'MinF', 'Min', 'libNtve_gf_MinInt', 'libNtve_gf_MinReal'}
CLAMP_FUNCS = {'libNtve_gf_ArithmeticIntClamp', 'libNtve_gf_ArithmeticRealClamp', 'ClampI', 'ClampF'}
ASSIGN = {'=', '+=', '-=', '*=', '/='}
COMPARE = {'==', '!=', '<', '>', '<=', '>=', '&&', '||'}


def join(ts):
    return ''.join(ts)


def split_args(ts):
    out, cur, depth = [], [], 0
    for t in ts:
        if t == ',' and depth == 0:
            out.append(cur)
            cur = []
            continue
        if t in ('(', '['):
            depth += 1
        elif t in (')', ']'):
            depth -= 1
        cur.append(t)
    if cur or out:
        out.append(cur)
    return out


def closing(ts, start):
    depth = 0
    for i in range(start, len(ts)):
        if ts[i] in ('(', '['):
            depth += 1
        elif ts[i] in (')', ']'):
            depth -= 1
            if depth == 0:
                return i
    return len(ts) - 1


def matching_open_end(ts, start=1):
    return closing(ts, start)


class SupplyAnalysis:
    def __init__(self, scripts, notes=''):
        import checks_ai as AI
        self.AI = AI
        self.scripts = []
        for name, src in scripts:
            self.scripts.append((name, AI.Script(decode(src))))
        self.notes = notes
        self.allowed = exceptions(notes, 'SUPPLY_DISPLAY_OK')
        self.globals = {}
        self.global_names = set()
        self.returns = {}
        self.params = {}
        self.functions = {}
        self.caps = set()
        self.findings = []
        for name, sc in self.scripts:
            outside = list(sc.m)
            for f in sc.funcs:
                self.functions[f['name']] = f
                for i in range(f['start'], min(len(outside), f['end'] + 1)):
                    outside[i] = '\n' if outside[i] == '\n' else ' '
            text = ''.join(outside)
            for m in re.finditer(r'\b(?:const\s+)?(?:int|fixed|string|text|playerprop)\s+(\w+)\s*(?:\[[^\]]*\])*\s*(?:=([^;]*))?;', text):
                self.global_names.add(m.group(1))
                if m.group(2):
                    init = m.group(2)
                    if 'c_playerPropSuppliesMade' in init:
                        self.globals[m.group(1)] = RAW
                    elif 'c_playerPropSuppliesLimit' in init:
                        self.globals[m.group(1)] = LIMIT
            for m in re.finditer(r'\bPlayerModifyProperty(?:Int|Fixed)\s*\(', sc.m):
                a = m.end() - 1
                b = AI.match_close(sc.m, a)
                ar = AI.args(sc.s[a + 1:b])
                if len(ar) == 4 and ar[1] == 'c_playerPropSuppliesLimit' and ar[2] == 'c_playerPropOperSetTo':
                    self.caps.add(re.sub(r'\s+', '', ar[3]))
                    value = sc.val(ar[3])
                    if value is not None:
                        self.caps.add(value)

    def get(self, name):
        if name in self.local_names:
            return self.env.get(name)
        if name in self.global_names:
            return self.globals.get(name)
        return self.env.get(name)

    def put(self, name, value):
        if name in self.global_names and name not in self.local_names:
            self.globals[name] = value
        else:
            self.env[name] = value

    def is_limit(self, ts, value):
        return value == LIMIT or join(ts) in self.caps

    def evaluate(self, tokens, report=True, line=0):
        """Return the tracked value of an expression and record UI calls."""
        values = []
        outer_compare = False
        i = 0
        while i < len(tokens):
            t = tokens[i]
            if re.fullmatch(r'[A-Za-z_]\w*', t):
                if i + 1 < len(tokens) and tokens[i + 1] == '(':
                    end = closing(tokens, i + 1)
                    argts = split_args(tokens[i + 2:end]) if end > i + 2 else []
                    vals = [self.evaluate(a, report, line) for a in argts]
                    v = None
                    if t in MIN_FUNCS and len(vals) == 2:
                        if RAW in vals:
                            other = [j for j in range(2)]
                            capped = any(vals[j] == RAW and self.is_limit(argts[1 - j], vals[1 - j]) for j in other)
                            v = None if capped else RAW
                        elif LIMIT in vals:
                            v = LIMIT
                    elif t in CLAMP_FUNCS and len(vals) == 3:
                        if vals[0] == RAW and self.is_limit(argts[2], vals[2]):
                            v = None
                        else:
                            v = vals[0]
                    elif UI_SINK.search(t):
                        if report and RAW in vals:
                            self.record(line, t)
                    elif t in self.functions:
                        for n, av in enumerate(vals):
                            if av in (RAW, LIMIT):
                                prev = self.params.setdefault(t, {}).get(n)
                                if prev != RAW:
                                    self.params[t][n] = av
                        v = self.returns.get(t)
                    elif t in ('PlayerModifyPropertyInt', 'PlayerModifyPropertyFixed'):
                        v = None
                    elif RAW in vals:
                        v = RAW
                    elif LIMIT in vals:
                        v = LIMIT
                    values.append(v)
                    i = end + 1
                    continue
                expr = t
                j = i + 1
                while j < len(tokens) and tokens[j] == '[':
                    end = closing(tokens, j)
                    j = end + 1
                expr = join(tokens[i:j])
                if t == 'c_playerPropSuppliesMade':
                    v = RAW
                elif t == 'c_playerPropSuppliesLimit':
                    v = LIMIT
                else:
                    v = self.get(t)
                if v == RAW and (expr in self.safe or t in self.safe):
                    v = None
                values.append(v)
                i = j
                continue
            if t in COMPARE:
                outer_compare = True
            i += 1
        if outer_compare:
            return None
        if RAW in values:
            return RAW
        if LIMIT in values:
            return LIMIT
        return None

    def record(self, line, sink):
        fn = self.fn['name']
        reason = self.allowed.get(fn)
        where = '%s:%d' % (self.filename, line)
        if reason:
            row = ('PASS', 'GEN-SUPPLY-01 %s in %s: documented exception :: %s' % (where, fn, reason))
        else:
            row = ('FAIL', 'GEN-SUPPLY-01 %s in %s passes uncapped supplied supply to %s; show MinI of c_playerPropSuppliesMade and c_playerPropSuppliesLimit'
                   % (where, fn, sink))
        if row not in self.findings:
            self.findings.append(row)

    def cap_conditions(self, cond):
        """Expressions below or at the limit when cond is true, and when it is false."""
        yes, no = set(), set()
        if '&&' in cond or '||' in cond:
            return yes, no
        for i, op in enumerate(cond):
            if op not in ('>', '>=', '<', '<='):
                continue
            left, right = cond[:i], cond[i + 1:]
            lv = self.evaluate(left, False)
            rv = self.evaluate(right, False)
            if op in ('<', '<='):
                left, right, lv, rv = right, left, rv, lv
                high = False
            else:
                high = True
            # Now the normalized condition is left > right.
            if self.is_limit(right, rv) and lv == RAW:
                (no if high else yes).add(join(left))
            break
        return yes, no

    def assignment(self, ts, safe=None):
        depth = 0
        for i, t in enumerate(ts):
            if t in ('(', '['):
                depth += 1
            elif t in (')', ']'):
                depth -= 1
            elif depth == 0 and t in ASSIGN:
                left = ts[:i]
                if not left:
                    return None
                # Skip array type prefixes: int[4] name = ...
                names = []
                depth2 = 0
                for x in left:
                    if x == '[':
                        depth2 += 1
                    elif x == ']':
                        depth2 -= 1
                    elif depth2 == 0 and re.fullmatch(r'[A-Za-z_]\w*', x):
                        names.append(x)
                if not names:
                    return None
                return names[-1], t, ts[i + 1:]
        return None

    def statement(self, ts, line, record):
        if not ts:
            return
        # Unbraced else and if statements.
        if ts[0] == 'else':
            before = self.safe
            self.safe = before | self.last_no
            self.statement(ts[1:], line, record)
            self.safe = before
            return
        if ts[0] == 'if' and len(ts) > 1 and ts[1] == '(':
            end = closing(ts, 1)
            cond = ts[2:end]
            self.evaluate(cond, record, line)
            before = self.safe
            yes, no = self.cap_conditions(cond)
            self.safe = before | yes
            self.last_no = no
            self.statement(ts[end + 1:], line, record)
            self.safe = before
            return
        if ts[0] == 'return':
            v = self.evaluate(ts[1:], record, line)
            if v:
                prev = self.current_return
                if prev != RAW:
                    self.current_return = v
            return
        a = self.assignment(ts)
        if a:
            name, op, rhs = a
            v = self.evaluate(rhs, record, line)
            if op != '=':
                old = self.get(name)
                if old == RAW or v == RAW:
                    v = RAW
                elif old == LIMIT or v == LIMIT:
                    v = LIMIT
            self.put(name, v)
            return
        self.evaluate(ts, record, line)

    def run_function(self, filename, sc, f, record):
        self.filename, self.fn = filename, f
        body = f['body']
        toks = []
        base_line = sc.s.count('\n', 0, f['body_start'] + 1) + 1
        line = base_line
        last = 0
        for m in TOKEN.finditer(body):
            line += body.count('\n', last, m.start())
            last = m.start()
            toks.append((m.group(0), line))
        self.env = {}
        self.local_names = set()
        self.safe = set()
        self.last_no = set()
        self.current_return = None

        params = [p.strip() for p in f['args'].split(',') if p.strip()]
        for n, p in enumerate(params):
            ids = re.findall(r'[A-Za-z_]\w*', re.sub(r'\[[^\]]*\]', '', p))
            if ids:
                name = ids[-1]
                self.local_names.add(name)
                if n in self.params.get(f['name'], {}):
                    self.env[name] = self.params[f['name']][n]
        for m in re.finditer(r'\b(?:int|fixed|string|text|bool|playerprop)\s+(\w+)\s*(?=\[|=|;)', body):
            self.local_names.add(m.group(1))

        stack = []
        cur, curline = [], base_line
        previous = None

        for t, ln in toks:
            if t == '{':
                header = cur
                cur = []
                before = set(self.safe)
                header_info = dict(before=before, no=set(), header=header, last_statement=[])
                h = header[1:] if header[:1] == ['else'] and header[1:2] == ['if'] else header
                if h[:1] == ['if'] and len(h) > 1 and h[1] == '(':
                    end = closing(h, 1)
                    cond = h[2:end]
                    self.evaluate(cond, record, ln)
                    yes, no = self.cap_conditions(cond)
                    self.safe |= yes
                    header_info['no'] = no
                elif header == ['else'] and previous is not None:
                    self.safe |= previous['no']
                elif h[:1] in (['while'], ['for']) and len(h) > 1:
                    self.evaluate(h[1:], record, ln)
                stack.append(header_info)
                continue
            if t == '}':
                if cur:
                    self.statement(cur, curline, record)
                    cur = []
                if stack:
                    block = stack.pop()
                    self.safe = set(block['before'])
                    # if (x > limit) { return limit; } makes the remaining code safe.
                    if block['last_statement'][:1] == ['return']:
                        self.safe |= block['no']
                    previous = block
                continue
            if t == ';':
                # A for-loop header contains semicolons; keep collecting until its closing parenthesis.
                if cur[:1] == ['for']:
                    depth = sum(1 if x == '(' else -1 if x == ')' else 0 for x in cur)
                    if depth > 0:
                        cur.append(t)
                        continue
                if stack:
                    stack[-1]['last_statement'] = cur
                self.statement(cur, curline, record)
                cur = []
                continue
            if not cur:
                curline = ln
            cur.append(t)

        v = self.current_return
        if v is None:
            self.returns.pop(f['name'], None)
        else:
            self.returns[f['name']] = v

    def run(self):
        funcs = [(name, sc, f) for name, sc in self.scripts for f in sc.funcs]
        for iteration in range(6):
            before = repr((sorted(self.returns.items()), sorted(self.globals.items()), sorted((k, sorted(v.items())) for k, v in self.params.items())))
            for name, sc, f in funcs:
                self.run_function(name, sc, f, False)
            after = repr((sorted(self.returns.items()), sorted(self.globals.items()), sorted((k, sorted(v.items())) for k, v in self.params.items())))
            if before == after:
                break
        self.findings = []
        for name, sc, f in funcs:
            self.run_function(name, sc, f, True)
        return self.findings


def script_files(files):
    return [(n.replace('\\', '/'), decode(files[n])) for n in sorted(files) if n.lower().endswith('.galaxy')]


def supply_findings(scripts, notes=''):
    if not any('c_playerPropSuppliesMade' in s for _, s in scripts):
        return []
    return SupplyAnalysis(scripts, notes).run()


def mod_findings(files, path):
    notes = notes_for(path, files)
    return morph_findings(files, notes) + supply_findings(script_files(files), notes)


from checks import check  # noqa: E402


@check('supply_display_cap', ['GEN-SUPPLY-01'], 'static')
def supply_display_cap(c):
    """Custom UI shows supply as the minimum of supplied supply and the supply limit."""
    import checks_ai as AI
    scripts = script_files(c.files)
    extra = AI.context_scripts(c)
    known = {s for _, s in scripts}
    for s in extra:
        if s not in known:
            scripts.append(('script', s))
            known.add(s)
    return supply_findings(scripts, notes_for(c.path, c.files)) or [('PASS', 'no custom UI shows uncapped supplied supply')]


@check('morph_actor_creation', ['GEN-MORPH-01'], 'static')
def morph_actor_creation(c):
    """Targets of custom morph and build abilities have an actor creation event for that ability."""
    return morph_findings(c.files, notes_for(c.path, c.files)) or [('PASS', 'every custom morph and build target has a matching actor creation event')]
