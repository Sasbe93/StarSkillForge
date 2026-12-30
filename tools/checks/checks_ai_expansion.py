"""GEN-AI-25: AI town halls built at a single resource plus an offset.

Only recognized patterns are judged; a pass is not proof of in-game behaviour.

  python3 tools/checks/checks_ai_expansion.py script.galaxy [more.galaxy]
"""
import collections, os, re, sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path: sys.path.insert(0, HERE)
import checks_ai as AI  # noqa: E402

HALLS = {'Hatchery', 'Lair', 'Hive', 'CommandCenter', 'OrbitalCommand', 'PlanetaryFortress', 'Nexus'}
BUILD = {'ZergBuild': {'0': 'Hatchery'}, 'TerranBuild': {'0': 'CommandCenter'}, 'ProtossBuild': {'0': 'Nexus'}}
RESOURCE = re.compile(r'mineral|geyser|vespene|resourceharvestable|c_unitFilter\w*Resource', re.I)
RES_NAME = re.compile(r'mineral|geyser|vespene|resource', re.I)
TYPES = r'unitgroup|unit|point|fixed|int|string|bool|order|abilcmd|region'
DECL = re.compile(r'\b(' + TYPES + r')\s*(?:\[[^\];]*\])?\s+([A-Za-z_]\w*)')
TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|\d+(?:\.\d*)?|\.\d+|[A-Za-z_]\w*|==|!=|<=|>=|&&|\|\||\S')
IDENT = re.compile(r'[A-Za-z_]\w*\Z')
LOG = re.compile(r'^(?:\w*(?:Log|log|Record|record|Print|print|Debug|debug)\w*|BankValueSet\w*|UIDisplayMessage|UIShowMessage\w*)$')
CARRY = {'unitgroup', 'unit', 'point', 'fixed', 'order'}

RESOURCE_TAINT = 1
OFFSET_TAINT = 2


def parse(text):
    toks = TOKEN.findall(text or '')
    pos = 0

    def seq(stops):
        nonlocal pos
        nodes = []
        while pos < len(toks):
            t = toks[pos]
            if t in stops: break
            pos += 1
            if t in ('(', '['):
                inner = seq({')' if t == '(' else ']'})
                if pos < len(toks): pos += 1
                nodes.append(('group', inner))
            elif IDENT.fullmatch(t):
                if pos < len(toks) and toks[pos] == '(':
                    pos += 1
                    aa = []
                    if pos < len(toks) and toks[pos] == ')':
                        pos += 1
                    else:
                        while pos < len(toks):
                            aa.append(seq({',', ')'}))
                            if pos >= len(toks): break
                            delim = toks[pos]; pos += 1
                            if delim == ')': break
                    nodes.append(('call', t, aa))
                else:
                    while pos < len(toks) and toks[pos] == '[':
                        pos += 1
                        seq({']'})
                        if pos < len(toks): pos += 1
                    nodes.append(('var', t))
            else:
                nodes.append(('tok', t))
        return nodes

    return seq(set())


def compact(nodes):
    """Render without the whitespace that would change string contents only outside strings."""
    out = []
    for n in nodes:
        if n[0] == 'call': out.append(n[1] + '(' + ','.join(compact(a) for a in n[2]) + ')')
        elif n[0] == 'group': out.append('(' + compact(n[1]) + ')')
        else: out.append(n[1])
    return ''.join(out)


def walk(nodes):
    for n in nodes:
        yield n
        if n[0] == 'call':
            for a in n[2]: yield from walk(a)
        elif n[0] == 'group':
            yield from walk(n[1])


def is_ai(name):
    if re.search(r'(?:^|_)(?:ai|AI|Ai|bot|Bot|computer|Computer|ComputerAI)(?:_|\d|[A-Z]|$)', name): return True
    if re.search(r'(?<=[a-z])(?:AI|Ai)(?=[A-Z_]|\d|$)|(?i:computer|computerai|botai)', name): return True
    return bool(re.search(r'(?i:expan)', name))


def catalogs(files):
    """Stock and custom town halls, their build commands and custom resources."""
    halls = set(HALLS)
    resources = set()
    units = []; abils = []
    for name, data in sorted((files or {}).items()):
        low = name.replace('/', '\\').lower()
        if not (low.endswith('unitdata.xml') or low.endswith('abildata.xml')): continue
        try:
            root = ET.fromstring(data if isinstance(data, (bytes, str)) else str(data))
        except (ET.ParseError, ValueError):
            continue
        (units if low.endswith('unitdata.xml') else abils).extend(list(root))
    for _ in range(len(units) + 1):
        changed = False
        for u in units:
            uid = u.get('id'); parent = u.get('parent')
            if not uid: continue
            if parent in halls and uid not in halls:
                halls.add(uid); changed = True
            if parent and (parent in resources or re.fullmatch(r'MineralField\w*|VespeneGeyser\w*', parent)) and uid not in resources:
                resources.add(uid); changed = True
        if not changed: break
    build = collections.defaultdict(dict)
    for k, v in BUILD.items(): build[k].update(v)
    by_id = collections.defaultdict(list)
    for a in abils:
        if a.get('id'): by_id[a.get('id')].append(a)

    def load(aid, seen):
        if aid in seen: return
        seen.add(aid)
        for a in by_id.get(aid, []):
            parent = a.get('parent')
            if parent:
                load(parent, seen)
                if parent in build and not build[aid]:
                    build[aid].update(build[parent])
            for info in a.findall('InfoArray'):
                idx = info.get('index') or ''
                m = re.fullmatch(r'Build(\d+)', idx)
                if m and (info.get('Unit') is not None):
                    build[aid][str(int(m.group(1)) - 1)] = info.get('Unit')
    for aid in by_id: load(aid, set())
    return halls, resources, build


def statements(sc, f):
    """Yield (absolute position, statement text) without comments."""
    body_m = sc.m[f['body_start'] + 1:f['end']]
    start = 0
    for m in re.finditer(r'[;{}]', body_m):
        end = m.start()
        chunk = sc.s[f['body_start'] + 1 + start:f['body_start'] + 1 + end]
        if chunk.strip():
            lead = len(chunk) - len(chunk.lstrip())
            yield f['body_start'] + 1 + start + lead, chunk.strip()
        start = m.end()


ASSIGN = re.compile(r'(?:const\s+)?(?:(?:' + TYPES + r')\s*(?:\[[^\];]*\])?\s+)?'
                    r'([A-Za-z_]\w*)\s*((?:\[[^\]]*\])*)\s*(\+=|-=|=(?!=))\s*(.+)\Z', re.S)


def loops(sc, f):
    for kind in ('for', 'while'):
        for h in re.finditer(r'\b' + kind + r'\s*\(', sc.m[f['body_start']:f['end']]):
            a = f['body_start'] + h.end() - 1
            b = AI.match_close(sc.m, a)
            if b < 0: continue
            st, en = sc.body_after(b + 1, f['end'])
            yield a, en, sc.s[a:en]


def strip_logging(body):
    out = []
    for part in re.split(r'(?<=[;{}])', body):
        m = re.match(r'\s*([A-Za-z_]\w*)\s*\(', part)
        if m and LOG.match(m.group(1)):
            continue
        out.append(part)
    # inline logging after an unbraced condition is left alone; it is uncommon.
    return ''.join(out)


def zero(nodes):
    t = compact(nodes).strip()
    return bool(re.fullmatch(r'[+-]?0+(?:\.0*)?', t))


def expansion_findings(src, files=None):
    if isinstance(src, (list, tuple)):
        scripts = list(src)
    else:
        scripts = [src]
    pieces = []; bounds = []; line = 1
    for i, s in enumerate(scripts):
        pieces.append(s)
        bounds.append((line, i))
        line += s.count('\n') + 1
    sc = AI.Script('\n'.join(pieces))
    halls, custom_res, build = catalogs(files)
    funcs = {f['name']: f for f in sc.funcs}

    def location(pos):
        ln = sc.line(pos)
        base, idx = bounds[0]
        for b in bounds:
            if b[0] <= ln: base, idx = b
            else: break
        return ln - base + 1, idx

    # Global declarations lie outside function bodies.
    outside = []; last = 0
    for f in sc.funcs:
        outside.append(sc.s[last:f['start']]); last = f['end'] + 1
    outside.append(sc.s[last:])
    global_text = '\n'.join(outside)

    decls = {'': {n: t for t, n in DECL.findall(global_text)}}
    params = {}
    stmts = {}
    returns = {}
    for name, f in funcs.items():
        d = {n: t for t, n in DECL.findall(f['args'])}
        ps = []
        for a in AI.args(f['args']):
            m = re.search(r'([A-Za-z_]\w*)\s*$', a)
            if m: ps.append(m.group(1))
        params[name] = ps
        d.update({n: t for t, n in DECL.findall(sc.m[f['body_start'] + 1:f['end']])})
        decls[name] = d
        stmts[name] = []
        returns[name] = []
        for pos, text in statements(sc, f):
            m = ASSIGN.match(text)
            if m:
                stmts[name].append((pos, m.group(1), m.group(3), m.group(4), parse(m.group(4))))
                continue
            m = re.match(r'return\s+(.+)\Z', text, re.S)
            if m: returns[name].append(parse(m.group(1)))

    def key(scope, var):
        return (scope, var) if scope and var in decls.get(scope, {}) else ('', var)

    def typ(scope, var):
        k = key(scope, var)
        return decls.get(k[0], {}).get(var)

    def custom_resource_text(text):
        if any(re.search(r'"' + re.escape(r) + r'"', text) for r in custom_res): return True
        return any(RESOURCE.search(s) for s in re.findall(r'"((?:\\.|[^"\\])*)"', text))

    taint = collections.defaultdict(int)
    ret = collections.defaultdict(int)

    def put(store, k, v):
        if v > store[k]:
            store[k] = v
            return True
        return False

    # Named resource units and resource parameters.
    for scope, d in decls.items():
        for var, t in d.items():
            if t in ('unit', 'unitgroup') and RES_NAME.search(var) and not re.search(r'worker|hall|town|extractor|refinery|assimilator', var, re.I):
                taint[(scope, var)] = RESOURCE_TAINT

    # Generic units that a function filters by a resource type.
    for name, f in funcs.items():
        for c in _conditions(sc, f):
            text = c
            if not custom_resource_text(text): continue
            # Only identify the unit whose type or filter is tested.
            for m in re.finditer(r'\b(?:UnitGetType|GetUnitType)\s*\(\s*([A-Za-z_]\w*)', text):
                taint[key(name, m.group(1))] = max(taint[key(name, m.group(1))], RESOURCE_TAINT)

    def ev(nodes, scope):
        if any(n[0] == 'tok' and n[1] in ('==', '!=', '<', '>', '<=', '>=', '&&', '||') for n in nodes):
            return 0
        best = 0
        for n in nodes:
            if n[0] == 'var':
                k = key(scope, n[1])
                t = typ(scope, n[1])
                if t in (None, 'unitgroup', 'unit', 'point', 'fixed', 'order'):
                    best = max(best, taint[k])
            elif n[0] == 'group':
                best = max(best, ev(n[1], scope))
            elif n[0] == 'call':
                best = max(best, call(n, scope))
        # Coordinate arithmetic: PointGetX(resource) + 6.0
        if best == RESOURCE_TAINT:
            for i, n in enumerate(nodes):
                if n[0] == 'tok' and n[1] in ('+', '-') and 0 < i < len(nodes) - 1:
                    left, right = nodes[:i], nodes[i + 1:]
                    lv, rv = ev(left, scope), ev(right, scope)
                    if (lv and not rv and not zero(right)) or (rv and not lv and not zero(left)):
                        return OFFSET_TAINT
        return best

    def arg(a, i, scope):
        return ev(a[i], scope) if i < len(a) else 0

    def call(n, scope):
        name, a = n[1], n[2]
        if name == 'UnitGroup':
            txt = compact([n])
            if custom_resource_text(txt): return RESOURCE_TAINT
            return 0
        if name in ('UnitGroupUnit', 'UnitGroupClosestToPoint', 'UnitGroupRandomUnit', 'UnitGroupFilter',
                    'UnitGroupFilterAlliance', 'UnitGetPosition', 'PointGetX', 'PointGetY', 'UnitLastCreated'):
            return arg(a, 0, scope)
        if name in ('PointWithOffset', 'PointWithOffsetPolar'):
            v = arg(a, 0, scope)
            if not v: return 0
            if len(a) >= 2 and zero(a[1]) and (name == 'PointWithOffsetPolar' or (len(a) >= 3 and zero(a[2]))):
                return v
            return OFFSET_TAINT
        if name in ('MidPoint', 'PointInterpolate', 'PointReflect'):
            vs = [ev(x, scope) for x in a[:2]]
            return OFFSET_TAINT if any(vs) else 0
        if name == 'Point':
            return max([ev(x, scope) for x in a] or [0])
        if name in ('UnitTypePlacementFromPoint', 'UnitTypePlacementTestsFromPoint'):
            return arg(a, 2, scope)
        if name == 'AIPlacementNearbyFindTest':
            return arg(a, 1, scope)
        if name in ('OrderTargetingPoint', 'OrderTargetingRelativePoint'):
            return arg(a, 1, scope)
        if name == 'OrderGetTargetPoint':
            return arg(a, 0, scope)
        if name in funcs:
            f = funcs[name]
            if f['type'] not in CARRY: return 0
            v = ret[name]
            if v: return v
            if f['type'] in ('unit', 'unitgroup', 'point') and RES_NAME.search(name) and not re.search(
                    r'worker|center|centre|centroid|middle', name, re.I):
                return RESOURCE_TAINT
            return 0
        if name in ('AbsF', 'Floor', 'Ceil', 'Round'):
            return arg(a, 0, scope)
        return 0

    # Collect calls once.
    body_calls = {}
    for name, f in funcs.items():
        cs = []
        bm = sc.m[f['body_start'] + 1:f['end']]
        for m in re.finditer(r'\b([A-Za-z_]\w*)\s*\(', bm):
            fn = m.group(1)
            if fn in AI.NOT_FUNCTIONS: continue
            a = f['body_start'] + 1 + m.end() - 1
            b = AI.match_close(sc.m, a)
            if b < 0: continue
            raw = AI.args(sc.s[a + 1:b])
            cs.append((f['body_start'] + 1 + m.start(), fn, raw))
        body_calls[name] = cs

    graph = {name: {fn for _, fn, _ in cs if fn in funcs} for name, cs in body_calls.items()}
    custom_calls = {}
    for name, cs in body_calls.items():
        custom_calls[name] = [(fn, [parse(x) for x in raw]) for _, fn, raw in cs if fn in funcs]

    for _ in range(30):
        changed = False
        for name, f in funcs.items():
            for _, var, op, _, nodes in stmts[name]:
                t = typ(name, var)
                if t is not None and t not in CARRY: continue
                k = key(name, var)
                v = ev(nodes, name)
                # A sum of several resources is an aggregate (for example a centroid), not a single resource.
                if t == 'fixed' and op in ('+=', '-='): continue
                if t == 'fixed' and v and any(n[0] == 'var' and n[1] == var for n in walk(nodes)) and any(
                        n[0] == 'tok' and n[1] in ('+', '-') for n in nodes):
                    continue
                if op in ('+=', '-='):
                    old = taint[k]
                    v = OFFSET_TAINT if old else 0
                changed |= put(taint, k, v)
            for nodes in returns[name]:
                if f['type'] in CARRY:
                    changed |= put(ret, name, ev(nodes, name))
            for fn, aa in custom_calls[name]:
                for i, a in enumerate(aa):
                    if i >= len(params[fn]): break
                    p = params[fn][i]
                    if typ(fn, p) in CARRY:
                        changed |= put(taint, (fn, p), ev(a, name))
        if not changed: break

    # String and command values used to identify town-hall construction.
    consts = {}
    for m in re.finditer(r'\bconst\s+string\s+(\w+)\s*=\s*"([^"]*)"\s*;', sc.s):
        consts[('', m.group(1))] = {m.group(2)}
    for n, v in (('c_ZB_Hatchery', 'Hatchery'), ('c_PB_Nexus', 'Nexus'), ('c_TB_CommandCenter', 'CommandCenter')):
        consts.setdefault(('', n), {v})
    commands = collections.defaultdict(set)

    def values(text, scope):
        text = text.strip()
        m = re.fullmatch(r'"([^"]*)"', text)
        if m: return {m.group(1)}
        if IDENT.fullmatch(text):
            return set(consts.get(key(scope, text), ()))
        return set()

    def command_halls(text, scope):
        text = AI.unwrap(text)
        m = re.fullmatch(r'AbilityCommand\s*\((.*)\)', text, re.S)
        if m:
            a = AI.args(m.group(1))
            out = set()
            if len(a) == 1:
                for v in values(a[0], scope):
                    ab, _, idx = v.partition(',')
                    mm = re.fullmatch(r'Build(\d+)', idx)
                    if mm and build.get(ab, {}).get(str(int(mm.group(1)) - 1)) in halls:
                        out.add(build[ab][str(int(mm.group(1)) - 1)])
            elif len(a) >= 2:
                idx = sc.val(a[1])
                if idx is None: idx = a[1].strip()
                for ab in values(a[0], scope):
                    unit = build.get(ab, {}).get(idx)
                    if unit in halls: out.add(unit)
            return out
        if IDENT.fullmatch(text):
            return set(commands.get(key(scope, text), ()))
        return set()

    for _ in range(12):
        changed = False
        for name in funcs:
            transfers = []
            for _, var, op, raw, _nodes in stmts[name]:
                if op == '=': transfers.append((key(name, var), raw, name))
            for fn, aa in custom_calls[name]:
                for i, a in enumerate(aa):
                    if i < len(params[fn]):
                        transfers.append(((fn, params[fn][i]), compact(a), name))
            for k, raw, scope in transfers:
                t = decls.get(k[0], {}).get(k[1])
                if t == 'string' or k in consts or (t is None and re.fullmatch(r'"[^"]*"', raw.strip())):
                    vs = values(raw, scope)
                    if vs:
                        old = consts.setdefault(k, set())
                        if not vs <= old:
                            old.update(vs); changed = True
                if t == 'abilcmd' or 'AbilityCommand' in raw or raw.strip() and command_halls(raw, scope):
                    cs = command_halls(raw, scope)
                    if cs and not cs <= commands[k]:
                        commands[k].update(cs); changed = True
        if not changed: break

    # AI roots and everything they reach.
    roots = set()
    for name, f in funcs.items():
        if is_ai(name):
            roots.add(name)
        elif re.search(r'\bc_playerTypeComputer\b|\bc_playerControl(?:Computer|AI)\w*', f['body']):
            roots.add(name)
    ai_reach = set(); stack = list(roots)
    while stack:
        n = stack.pop()
        if n in ai_reach: continue
        ai_reach.add(n); stack.extend(graph.get(n, ()))

    sinks = []
    for name, cs in body_calls.items():
        if name not in ai_reach: continue
        for pos, fn, raw in cs:
            target = None; hs = set()
            if fn in ('OrderTargetingPoint', 'OrderTargetingRelativePoint') and len(raw) >= 2:
                hs = command_halls(raw[0], name); target = raw[1]
            elif fn in ('UnitCreate',) and len(raw) >= 5:
                hs = values(raw[1], name) & halls; target = raw[4]
            if fn and target is not None and hs:
                nodes = parse(target)
                if ev(nodes, name) == OFFSET_TAINT:
                    sinks.append((name, pos, sorted(hs)[0]))

    out = []
    reported = set()
    for name, pos, hall in sinks:
        # Functions that compute or validate this placement.
        ctx = set(); stack = [(name, 0)]
        while stack:
            n, depth = stack.pop()
            if n in ctx: continue
            ctx.add(n)
            if depth >= 4: continue
            for callee in graph.get(n, ()):
                if LOG.match(callee): continue
                stack.append((callee, depth + 1))
        # A generic builder may receive a point that its caller has already validated.
        caller_stack = [(name, 0)]
        while caller_stack:
            n, depth = caller_stack.pop()
            if depth >= 2: break
            if not any(typ(n, p) in ('point', 'unit', 'order') and taint[(n, p)] for p in params[n]): break
            for caller in funcs:
                if n in graph[caller] and caller not in ctx:
                    ctx.add(caller)
                    caller_stack.append((caller, depth + 1))
        bodies = {n: strip_logging(funcs[n]['body']) for n in sorted(ctx)}
        cliff = any(cliff_checked(b) for b in bodies.values())
        multi = any(multi_resource(sc, funcs[n], funcs) for n in sorted(ctx))
        if cliff and multi: continue
        missing = []
        if not cliff: missing.append('no cliff-level check')
        if not multi: missing.append('no multi-resource distance criterion')
        ln, idx = location(pos)
        k = (name,)
        if k in reported: continue
        reported.add(k)
        severity = 'FAIL' if not cliff and not multi else 'WARN'
        where = 'script line %d' % ln
        if len(scripts) > 1: where = 'script %d line %d' % (idx + 1, ln)
        out.append((severity, '%s: GEN-AI-25: %s builds %s at a single resource plus an offset (%s); use the intended base spot: '
                    'cluster the base\'s minerals and geysers, check the whole footprint on their cliff level and balance '
                    'distances to all of those resources' % (where, name, hall, ', '.join(missing))))
    return out


def _conditions(self, f):
    body = self.s[f['body_start'] + 1:f['end']]
    bm = self.m[f['body_start'] + 1:f['end']]
    for h in re.finditer(r'\b(?:if|while)\s*\(', bm):
        a = h.end() - 1
        b = AI.match_close(bm, a)
        if b >= 0: yield body[a + 1:b]
    for m in re.finditer(r'\breturn\s+([^;]+);', body):
        yield m.group(1)


CLIFF = re.compile(r'\b(?:CliffLevel|PointPathingCliffLevel)\s*\(')
HEIGHT = re.compile(r'\b(?:WorldHeight|PointGetHeight)\s*\(')


def _control_text(body):
    out = []
    mask = AI.strip(body, strings=True)
    for h in re.finditer(r'\b(?:if|while|for)\s*\(', mask):
        a = h.end() - 1; b = AI.match_close(mask, a)
        if b >= 0: out.append(body[a + 1:b])
    out += re.findall(r'\breturn\s+([^;]+);', body)
    return out


def cliff_checked(body):
    """True when terrain level or height influences a condition or a returned decision."""
    terrain = set()
    parts = re.split(r'[;{}]', body)
    assigns = []
    for p in parts:
        m = ASSIGN.match(p.strip())
        if m: assigns.append((m.group(1), m.group(4), m.group(2)))

    def has(text):
        if CLIFF.search(text) or HEIGHT.search(text): return True
        clean = AI.strip(text, strings=True)
        return any(re.search(r'\b' + re.escape(v) + r'\b', clean) for v in terrain)

    for _ in range(8):
        changed = False
        for var, rhs, index in assigns:
            if var not in terrain and has(rhs):
                terrain.add(var); changed = True
        if not changed: break
    for c in _control_text(body):
        if not has(c): continue
        # Returning a terrain value from a helper is also a check when the caller uses another helper.
        if CLIFF.search(c) or any(re.search(r'\b' + re.escape(v) + r'\b', AI.strip(c, strings=True)) for v in terrain):
            return True
        if HEIGHT.search(c) and re.search(r'==|!=|<|>', c): return True
    return False


DIST = re.compile(r'\b(?:DistanceBetweenPoints|DistanceSquaredBetweenPoints|UnitDistanceBetween|UnitDistanceBetweenUnit|'
                  r'[A-Za-z_]\w*(?:Gap|Gaps|Distance|Distances|Dist|Score)\w*)\s*\(')
def multi_resource(sc, f, funcs):
    """A loop that evaluates distances from a candidate location to several resources of a base."""
    body = strip_logging(f['body'])
    local = AI.Script('void __f () {' + body + '}')
    if not local.funcs: return False
    lf = local.funcs[0]
    resource_text = body
    # Cached resource arrays and indexes.
    def resource_related(text):
        if re.search(r'mineral|geyser|vespene|resource', text, re.I): return True
        return bool(re.search(r'(?:^|_)(?:res|resources|patches)\w*|[a-z](?:Res|Mineral|Minerals|Geyser)\w*', text, re.I))

    helper_gap = set()
    for n in set(re.findall(r'\b(\w+)\s*\(', body)):
        g = funcs.get(n)
        if g and re.search(r'gap|dist|score', n, re.I):
            helper_gap.add(n)

    found = list(loops(local, lf))
    for a, en, loop in found:
        calls = list(DIST.finditer(loop))
        coordinate = 'SquareRoot' in loop and re.search(r'PointGet[XY]', loop)
        if not calls and not coordinate: continue
        if not (resource_related(loop) or resource_related(resource_text)): continue

        # Ignore choosing the resource nearest to the AI's home base.
        distance_calls = []
        for c in calls:
            op = c.end() - 1
            cl = AI.match_close(loop, op)
            if cl >= 0: distance_calls.append(loop[c.start():cl + 1])
        home_only = bool(distance_calls) and all(re.search(r'home|mainbase|maintown|startloc', d, re.I) for d in distance_calls)
        if home_only and not coordinate: continue

        aggregate = False
        if re.search(r'\b\w*(?:sum|total|score|spread|gap|minGap|maxD|maxDist|minDist|minD|farth\w*|balance)\w*\s*(\+=|=)', loop, re.I):
            aggregate = True
        if re.search(r'\+\=', loop) and (distance_calls or coordinate):
            aggregate = True
        # Every resource must satisfy a distance limit for the same candidate.
        if not aggregate:
            for c in local.conditions("if"):
                if a <= c['pos'] < en and re.search(r'\b(?:break|continue)\b|\b\w*(?:ok|valid|good|fit)\w*\s*=\s*false', c['body'], re.I):
                    if DIST.search(c['cond']):
                        aggregate = True
        if aggregate:
            # Aggregation must involve the distance or the resource loop, not only coordinates.
            if distance_calls or helper_gap:
                return True
            if coordinate and re.search(r'\b\w*(?:dist|gap|max|min|score)\w*', loop, re.I):
                return True
    return False


AI_OK = 'no AI town hall placed at an unchecked single-resource offset found'


def register():
    from checks import check

    @check('ai_expansion_placement', ['GEN-AI-25'], 'static')
    def ai_expansion_placement(c):
        """AI town halls are not built at a single resource plus an offset without checking the cliff level and the distances to all resources of the base."""
        files = {k: (v if isinstance(v, bytes) else str(v).encode()) for k, v in (getattr(c, 'files', {}) or {}).items()}
        return AI.result(expansion_findings(AI.context_scripts(c), files), AI_OK)


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(2)
    sources = []
    for path in sys.argv[1:]:
        with open(path, encoding='utf-8', errors='replace') as fh: sources.append(fh.read())
    rows = expansion_findings(sources)
    for st, msg in rows: print('%s %s' % (st, msg))
    sys.exit(1 if any(st == 'FAIL' for st, _ in rows) else 0)
else:
    import checks as _checks  # noqa: F401
    if hasattr(_checks, 'check'):
        register()
