"""Custom AI quality checks: faction unit permissions, whole-game snapshot logs, defense and attack readiness.

Only recognized patterns are judged. Permission conflicts and hard snapshot limits FAIL; heuristic defense and
attack-readiness findings only WARN. Scripts without these patterns pass.
Unfiltered defense that returns from the AI update also fails, unless the design note documents AI_DEFENSE_OK.

  python3 tools/checks/checks_ai.py script.galaxy [more.galaxy]
"""
import collections, html, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path: sys.path.insert(0, HERE)

STOCK_WORKERS = {'SCV', 'Drone', 'Probe'}
NOT_FUNCTIONS = {'if', 'else', 'for', 'while', 'switch', 'return'}


def strip(src, strings=False):
    """Remove comments, preserving offsets and lines. Optionally blank string contents too."""
    def rep(m):
        t = m.group(0)
        if t.startswith('"'):
            if not strings: return t
            return '"' + ''.join('\n' if ch == '\n' else ' ' for ch in t[1:-1]) + '"'
        return ''.join('\n' if ch == '\n' else ' ' for ch in t)
    return re.sub(r'"(?:\\.|[^"\\\n])*"|//[^\n]*|/\*.*?\*/', rep, src, flags=re.S)


def match_close(mask, start):
    """Index of the bracket closing the one at start, or -1."""
    pairs = {'(': ')', '{': '}', '[': ']'}
    if start < 0 or start >= len(mask) or mask[start] not in pairs: return -1
    op = mask[start]; cl = pairs[op]; depth = 0
    for i in range(start, len(mask)):
        if mask[i] == op: depth += 1
        elif mask[i] == cl:
            depth -= 1
            if depth == 0: return i
    return -1


class Script:
    def __init__(self, src):
        self.s = strip(src)
        self.m = strip(src, strings=True)
        self.consts = {k: v for k, v in re.findall(r'\bconst\s+int\s+(\w+)\s*=\s*(-?\d+)\s*;', self.s)}
        self.consts_alias = dict(re.findall(r'\bconst\s+int\s+(\w+)\s*=\s*([A-Za-z_]\w*)\s*;', self.s))
        self.funcs = []
        head = re.compile(r'\b(\w+)\s+(\w+)\s*\(([^;{}()]*)\)\s*\{')
        for h in head.finditer(self.m):
            typ, name, args = h.groups()
            if typ in NOT_FUNCTIONS or name in NOT_FUNCTIONS: continue
            a = h.end() - 1; b = match_close(self.m, a)
            if b < 0: continue
            if self.funcs and a < self.funcs[-1]['end']: continue
            self.funcs.append(dict(type=typ, name=name, args=args, start=h.start(), body_start=a, end=b,
                                   body=self.s[a + 1:b]))

    def val(self, x):
        x = x.strip()
        for _ in range(8):
            if re.fullmatch(r'-?\d+', x): return x
            if x in self.consts: return self.consts[x]
            if x in self.consts_alias: x = self.consts_alias[x]; continue
            return None
        return None

    def line(self, pos):
        return self.s.count('\n', 0, pos) + 1

    def owner(self, pos):
        for f in self.funcs:
            if f['body_start'] < pos < f['end']: return f
        return None

    def body_after(self, pos, limit=None):
        """(start, end) of the statement or block following a condition ending before pos."""
        limit = len(self.m) if limit is None else limit
        i = pos
        while i < limit and self.m[i].isspace(): i += 1
        if i >= limit: return i, i
        if self.m[i] == '{':
            e = match_close(self.m, i)
            return (i + 1, e) if e >= 0 else (i, limit)
        # unbraced nested statement
        h = re.match(r'(?:if|for|while)\s*\(', self.m[i:limit])
        if h:
            return i, i   # not analysed: conservative
        e = self.m.find(';', i, limit)
        return (i, e + 1) if e >= 0 else (i, limit)

    def conditions(self, kind='if'):
        for h in re.finditer(r'\b' + kind + r'\s*\(', self.m):
            a = h.end() - 1; b = match_close(self.m, a)
            if b < 0: continue
            f = self.owner(h.start())
            if not f: continue
            st, en = self.body_after(b + 1, f['end'])
            yield dict(pos=h.start(), cond=self.s[a + 1:b], start=st, end=en, body=self.s[st:en], func=f)


def args(text):
    out = []; depth = 0; cur = ''; quoted = False; esc = False
    for ch in text:
        if quoted:
            cur += ch
            if esc: esc = False
            elif ch == '\\': esc = True
            elif ch == '"': quoted = False
            continue
        if ch == '"': quoted = True
        if ch in '([': depth += 1
        if ch in ')]': depth -= 1
        if ch == ',' and depth == 0:
            out.append(cur.strip()); cur = ''
        else: cur += ch
    if cur.strip(): out.append(cur.strip())
    return out


def permission_calls(sc):
    out = []
    for h in re.finditer(r'\bTechTreeUnitAllow\s*\(', sc.m):
        a = h.end() - 1; b = match_close(sc.m, a)
        if b < 0: continue
        p = args(sc.s[a + 1:b])
        if len(p) == 3:
            out.append(dict(pos=h.start(), player=p[0], unit=p[1], value=p[2], func=sc.owner(h.start())))
    return out


def literal(x):
    m = re.fullmatch(r'"([^"]*)"', x.strip())
    return m.group(1) if m else None


def table(sc, name):
    """{index: right-hand side} of constant-index assignments, and whether dynamic assignments exist."""
    d = collections.OrderedDict(); dynamic = False
    for h in re.finditer(r'\b' + re.escape(name) + r'\s*\[([^\]\n]+)\]\s*=(?!=)\s*([^;]+);', sc.s):
        k = sc.val(h.group(1))
        if k is None: dynamic = True
        else: d[k] = h.group(2).strip()
    return d, dynamic


def worker_map(sc):
    """Read simple faction-to-worker functions; return a list of mappings (mapper, default)."""
    maps = []
    for f in sc.funcs:
        if f['type'] != 'string' or not re.search(r'worker', f['name'], re.I): continue
        a = re.fullmatch(r'\s*int\s+(\w+)\s*', f['args'])
        if not a: continue
        v = re.escape(a.group(1))
        pat = re.compile(r'\bif\s*\(\s*(?:' + v + r'\s*==\s*(-?\w+)|(-?\w+)\s*==\s*' + v + r')\s*\)\s*(?:\{\s*)?return\s+"([^"]+)"\s*;\s*\}?')
        mapping = {}; ok = True
        for h in pat.finditer(f['body']):
            k = sc.val(h.group(1) or h.group(2))
            if k is None: ok = False
            else: mapping[k] = h.group(3)
        rest = pat.sub('', f['body']).strip()
        d = re.fullmatch(r'return\s+"([^"]+)"\s*;', rest)
        if ok and mapping and d:
            maps.append((f['name'], mapping, d.group(1)))
    return maps


def enclosing_for(sc, pos, f):
    best = None
    for h in re.finditer(r'\bfor\s*\(', sc.m[f['body_start']:pos]):
        a = f['body_start'] + h.end() - 1; b = match_close(sc.m, a)
        if b < 0 or b >= pos: continue
        st, en = sc.body_after(b + 1, f['end'])
        if st <= pos < en:
            best = sc.s[a + 1:b]
    return best


def loop_range(sc, header, idx):
    if not header: return None
    m = re.fullmatch(r'\s*(?:int\s+)?' + re.escape(idx) + r'\s*=\s*(\w+)\s*;\s*' + re.escape(idx) +
                     r'\s*(<|<=)\s*(\w+)\s*;\s*' + re.escape(idx) + r'\s*(?:\+=\s*1|\+\+|=)\s*(?:.*)', header, re.S)
    if not m: return None
    lo, hi = sc.val(m.group(1)), sc.val(m.group(3))
    if lo is None or hi is None: return None
    hi = int(hi) + (1 if m.group(2) == '<=' else 0)
    return int(lo), hi


FACTION = re.compile(r'role|faction|race|brood|tribe|clan|variant|subfaction|allegiance', re.I)


def permission_findings(src):
    sc = Script(src); out = []
    calls = permission_calls(sc)
    maps = worker_map(sc)
    def worker(f):
        res = set()
        for _, mp, default in maps: res.add(mp.get(f, default))
        return res

    conflicts = collections.OrderedDict()   # (faction, unit) -> (line, reason)
    conflict_pos = {}
    factions_all = set()

    def add(f, unit, pos, why):
        conflicts.setdefault((f, unit), (sc.line(pos), why))
        conflict_pos.setdefault((f, unit), pos)

    for c in sc.conditions():
        if not c['body']: continue
        u = re.match(r'\s*(\w+)\s*\[\s*(\w+)\s*\]\s*!=\s*([^!=]+?)\s*$', c['cond'])
        if u:
            roles, idx, who = u.groups()
        else:
            u = re.match(r'\s*([^!=]+?)\s*!=\s*(\w+)\s*\[\s*(\w+)\s*\]\s*$', c['cond'])
            if not u: continue
            who, roles, idx = u.groups()
        dis = [x for x in calls if c['start'] <= x['pos'] < c['end'] and x['value'] == 'false']
        for x in dis:
            a = re.fullmatch(r'(\w+)\s*\[\s*' + re.escape(idx) + r'\s*\]', x['unit'])
            if not a: continue
            units = a.group(1)
            ut, d1 = table(sc, units); rt, d2 = table(sc, roles)
            entries = []
            rng = loop_range(sc, enclosing_for(sc, c['pos'], c['func']), idx)
            for k, value in ut.items():
                if k not in rt: continue
                un, fa = literal(value), sc.val(rt[k])
                if un is None or fa is None:
                    d1 = True; continue
                if rng and not (rng[0] <= int(k) < rng[1]): continue
                entries.append((un, fa))
            factions = list(dict.fromkeys(fa for _, fa in entries))
            for _, mp, _ in maps:
                for fa in mp:
                    if fa not in factions: factions.append(fa)
            factions_all.update(factions)
            for fa in factions:
                for un, owner in entries:
                    if owner == fa: continue
                    own = any(un == u2 and fa == o2 for u2, o2 in entries)
                    if own:
                        add(fa, un, x['pos'], 'the unit is listed for this faction, but another faction\'s entry disables it')
                    elif un in worker(fa):
                        add(fa, un, x['pos'], 'this faction uses the unit as its worker, and another faction\'s entry disables it')
            if d1:
                # Dynamic tables cannot be simulated reliably: report the conflict as a warning below.
                sc_dynamic = getattr(sc, 'dynamic', set()); sc_dynamic.update(sc.line(x['pos']) for x in dis)
                sc.dynamic = sc_dynamic

    # Unrolled literal form: if (role != 1) { TechTreeUnitAllow(p, "Drone", false); }
    groups = collections.defaultdict(list)
    for c in sc.conditions():
        m = re.fullmatch(r'\s*(-?\w+(?:\s*\([^()]*\))?)\s*!=\s*(-?\w+(?:\s*\([^()]*\))?)\s*', c['cond'])
        if not m: continue
        left, right = m.groups()
        if sc.val(right) is not None and sc.val(left) is None: who, fa = left, sc.val(right)
        elif sc.val(left) is not None and sc.val(right) is None: who, fa = right, sc.val(left)
        else: continue
        # The same pattern can control mission phases or difficulty; those are not necessarily factions.
        call = re.fullmatch(r'\s*(\w+)\s*\(.*\)\s*', who, re.S)
        who_name = call.group(1) if call else who
        if not FACTION.search(who_name): continue
        for x in calls:
            if c['start'] <= x['pos'] < c['end'] and x['value'] == 'false' and literal(x['unit']):
                groups[(c['func']['name'], who, literal(x['unit']))].append((fa, x['pos']))
    for (_, _, un), rows in groups.items():
        fs = list(dict.fromkeys(fa for fa, _ in rows))
        if len(fs) > 1:
            for fa in fs: add(fa, un, rows[0][1], 'the unit is listed for this faction, but another faction\'s entry disables it')
        factions_all.update(fs)

    # Workers disabled by a removal list inside the same kind of faction setup.
    setup_funcs = set()
    for x in calls:
        if x['func'] and re.search(r'worker|tech|permission|faction|role', x['func']['name'], re.I):
            setup_funcs.add(x['func']['name'])
    for x in calls:
        f = x['func']
        if not f or x['value'] != 'false' or f['name'] not in setup_funcs: continue
        # Only loops that unconditionally disable every entry of a removal list.
        a = re.fullmatch(r'(\w+)\s*\[\s*(\w+)\s*\]', x['unit'])
        if not a: continue
        header = enclosing_for(sc, x['pos'], f)
        if not header: continue
        nested = [c for c in sc.conditions() if c['func'] is f and c['start'] <= x['pos'] < c['end']]
        if nested: continue
        name = a.group(1)
        if not re.search(r'remov|deny|denied|disabl|forbid|ban', name, re.I): continue
        t, dyn = table(sc, name)
        if dyn: continue
        rng = loop_range(sc, header, a.group(2))
        for k, value in t.items():
            un = literal(value)
            if un is None or (rng and not (rng[0] <= int(k) < rng[1])): continue
            for fa in sorted(factions_all):
                if un in worker(fa):
                    add(fa, un, x['pos'], 'a removal list disables this faction\'s worker')

    dynamic = getattr(sc, 'dynamic', set())
    enables = [x for x in calls if x['value'] != 'false']
    for (fa, un), (ln, why) in conflicts.items():
        is_worker = un in worker(fa) if maps else un in STOCK_WORKERS
        possible = [x for x in enables if literal(x['unit']) in (None, un)]
        # A later unconditional re-enable of this literal unit in the same function resolves the conflict.
        resolved = False
        for x in possible:
            f = x['func']
            if literal(x['unit']) == un and x['value'] == 'true' and f and f['body_start'] < _offset(sc, ln) <= f['end'] \
                    and x['pos'] > conflict_pos.get((fa, un), len(sc.s)) and _top_level(sc, f, x['pos']):
                resolved = True
        if resolved: continue
        msg = 'script line %d: faction %s cannot use %s%s: %s' % (ln, fa, un, ' (its worker)' if is_worker else '', why)
        if possible or ln in dynamic:
            out.append(('WARN', msg + '; check that the script re-enables it for every faction that needs it'))
        else:
            out.append(('FAIL', msg + '; allow a unit when any ownership entry matches the faction'))

    return out


def _offset(sc, ln):
    pos = 0
    for _ in range(ln - 1):
        n = sc.s.find('\n', pos)
        if n < 0: return len(sc.s)
        pos = n + 1
    return pos


def _top_level(sc, f, pos):
    depth = 0
    for ch in sc.m[f['body_start'] + 1:pos]:
        if ch == '{': depth += 1
        elif ch == '}': depth -= 1
    return depth == 0


def split_logic(cond, op):
    parts = []; depth = 0; cur = ''; i = 0
    while i < len(cond):
        ch = cond[i]
        if ch in '([': depth += 1
        elif ch in ')]': depth -= 1
        if depth == 0 and cond.startswith(op, i):
            parts.append(cur.strip()); cur = ''; i += len(op); continue
        cur += ch; i += 1
    parts.append(cur.strip())
    return parts


def unwrap(x):
    x = x.strip()
    while x.startswith('(') and match_close(x, 0) == len(x) - 1:
        x = x[1:-1].strip()
    return x


LOG_WRITE = re.compile(r'\bBank(?:ValueSet\w*|Save)\s*\(|\b\w*(?:Log|Save|Snap|Snapshot)\w*\s*\(')


def is_log_counter(name):
    n = name.lower()
    return bool(re.search(r'snap', n) or re.search(r'minute', n) or re.search(r'min(?:s)?(?:count|logged)', n)
                or (re.search(r'(?:^|_)(?:log|lg|logger)', n) and re.search(r'count|tick|index|idx', n)))


def logging_context(sc, f, seen=None, depth=0):
    seen = set() if seen is None else seen
    if f['name'] in seen or depth > 2: return False
    seen.add(f['name'])
    if re.search(r'\bBank(?:ValueSet\w*|Save|KeyExists)\b', f['body']): return True
    byname = {x['name']: x for x in sc.funcs}
    for callee in set(re.findall(r'\b(\w+)\s*\(', f['body'])):
        if callee in byname and logging_context(sc, byname[callee], seen, depth + 1): return True
    return False


LOG_FUNCTION = re.compile(r'snap|log|^lg_|_lg_|logger|record|diagnos|telemetry', re.I)
GAMEPLAY = re.compile(r'\b(?:UnitCreate\w*|UnitIssueOrder|UnitGroupIssueOrder|UnitKill|UnitRemove|PlayerModifyProperty\w*|'
                      r'AI\w+Start|GameOver|TriggerExecute)\s*\(')


def logging_findings_branch_else(sc, c):
    """The else branch of an if statement, or None. Handles chained else-if as one following statement."""
    f = c['func']
    i = c['end']
    # body_after returns the inside of a braced block.
    if i < len(sc.m) and sc.m[i] == '}':
        i += 1
    m = re.match(r'\s*else\b', sc.m[i:f['end']])
    if not m: return None
    st = i + m.end()
    rest = sc.m[st:f['end']]
    h = re.match(r'\s*if\s*\(', rest)
    if h:
        a = st + h.end() - 1; b = match_close(sc.m, a)
        if b < 0: return None
        st2, en2 = sc.body_after(b + 1, f['end'])
        sub = dict(func=f, start=st2, end=en2)
        tail = logging_findings_branch_else(sc, sub)
        return sc.m[st2:en2] + ('\n' + tail if tail else '')
    st2, en2 = sc.body_after(st, f['end'])
    return sc.m[st2:en2]


CMP = re.compile(r'^\s*(\w+)\s*(<=|>=|<|>|==)\s*(\w+)\s*$')
FLIP = {'<': '>', '>': '<', '<=': '>=', '>=': '<=', '==': '=='}


def compare(sc, term):
    m = CMP.match(unwrap(term))
    if not m: return None
    a, op, b = m.groups()
    if is_log_counter(a) and sc.val(b) is not None and sc.val(a) is None:
        return a, op, b
    if is_log_counter(b) and sc.val(a) is not None and sc.val(b) is None:
        return b, FLIP[op], a
    return None


def stops(body):
    b = body.strip()
    if not b: return False
    stmts = [x.strip() for x in b.split(';') if x.strip()]
    return all(re.fullmatch(r'return(?:\s+\w+)?|break|(?:TimerStop|TriggerStop|TriggerEnable)\s*\(.*\)', x, re.S) for x in stmts) \
        and any(x.startswith(('return', 'break', 'TimerStop', 'TriggerStop')) or re.match(r'TriggerEnable\s*\(.*false', x) for x in stmts)


def logging_findings(src):
    sc = Script(src); out = []
    for c in sc.conditions():
        f = c['func']; cond = unwrap(c['cond']); body = c['body']
        if not body.strip(): continue
        body_mask = sc.m[c['start']:c['end']]
        found = []
        ors = split_logic(cond, '||'); ands = split_logic(cond, '&&')
        if stops(body) and len(ands) == 1:
            for t in ors:
                cp = compare(sc, t)
                if cp and cp[1] in ('>=', '>', '=='): found.append(cp)
        if len(ors) == 1 and not stops(body):
            for t in ands:
                cp = compare(sc, t)
                if cp and cp[1] in ('<', '<=') and LOG_WRITE.search(body_mask):
                    found.append(cp)
        if not found or not logging_context(sc, f): continue
        for name, op, limit in found:
            # A time-based gameplay phase is not a snapshot limit, even if the same function also saves a bank.
            if stops(body):
                rest = sc.m[c['end']:f['end']]
                if re.match(r'\s*break\b', body): continue   # leaving one loop does not stop the whole logger
                if not (LOG_FUNCTION.search(f['name']) or re.search(r'snap', name, re.I) or LOG_FUNCTION.search(name)):
                    if GAMEPLAY.search(rest) or not LOG_WRITE.search(rest): continue
            else:
                alternative = logging_findings_branch_else(sc, c)
                # The other branch keeps recording (for example, less frequent snapshots): thinning, not a stop.
                if alternative and LOG_WRITE.search(alternative): continue
                if not (LOG_FUNCTION.search(f['name']) or re.search(r'snap', name, re.I) or LOG_FUNCTION.search(name)):
                    if GAMEPLAY.search(body_mask): continue
            # A capped event buffer named "...Log..." is permitted by the logging rules; snapshots are not.
            if not re.search(r'snap|minute|min(?:s)?(?:count|logged)', name, re.I):
                if not re.search(r'snap|minute', f['name'] + ' ' + body, re.I): continue
            # Modulo ring buffers and thinning branches that still write are not hard stops.
            if re.search(r'\b' + re.escape(name) + r'\s*=\s*0\s*;', f['body']): continue
            # Plain minute values are often used for gameplay phases: warn unless the counter or function is a logger.
            explicit = bool(LOG_FUNCTION.search(f['name']) or LOG_FUNCTION.search(name)
                            or re.search(r'min(?:ute)?s?(?:count|logged)', name, re.I))
            if explicit:
                out.append(('FAIL', 'script line %d: %s stops recording because of %s %s %s; keep periodic snapshots until the game ends '
                            '(wrap or thin old records and note that in the log)' % (sc.line(c['pos']), f['name'], name, op, limit)))
            else:
                out.append(('WARN', 'script line %d: %s may stop recording because of %s %s %s; check that periodic snapshots continue '
                            'until the game ends' % (sc.line(c['pos']), f['name'], name, op, limit)))
    return out


def defense_findings(src):
    sc = Script(src); out = []
    for f in sc.funcs:
        b = f['body']
        if not re.search(r'defen[cs]e|threat|intrud', b, re.I): continue
        assigns = list(re.finditer(r'\b(\w*(?:threat|intrud|invader|attacker)\w*)\s*=\s*UnitGroup\s*\(', sc.m[f['body_start'] + 1:f['end']], re.I))
        for a in assigns:
            start = f['body_start'] + 1 + a.end() - 1
            end = match_close(sc.m, start)
            if end < 0: continue
            call = args(sc.s[start + 1:end])
            if len(call) < 4 or call[0] != 'null' or not call[2].startswith('RegionCircle'): continue
            flt = re.fullmatch(r'UnitFilterStr\s*\(\s*"([^"]*)"\s*\)', call[3])
            if not flt: continue
            req, _, exc = flt.group(1).partition(';')
            excluded = {x.strip().lower() for x in exc.split(',')}
            if req.strip() not in ('-', '') and re.search(r'army|missile|melee|ranged|weapon', req, re.I): continue
            if 'structure' in excluded and 'worker' in excluded: continue
            var = a.group(1); after = end
            for c in sc.conditions():
                if c['func'] is not f or c['pos'] < after: continue
                if not re.search(r'\b' + re.escape(var) + r'\b', c['cond']): continue
                between = sc.s[after:c['pos']]
                # Any filtering between collecting and testing the group makes this heuristic inapplicable.
                if re.search(r'\b(?:UnitGroupRemove\w*|UnitFilterMatch|UnitGetType|GetUnitType)\b|\b\w*(?:Filter|Harmless|IsThreat)\w*\s*\(', between): break
                if re.search(r'\b' + re.escape(var) + r'\s*=(?!=)', between): break
                evidence = c['cond'] + ' ' + sc.m[c['start']:c['end']]
                if re.search(r'\b(?:UnitGroupRemove\w*|UnitFilterMatch|UnitGetType|GetUnitType|UnitHasWeapon\w*|UnitWeapons\w*)\b'
                             r'|\b\w*(?:Filter|Harmless|IsThreat|RealThreat|HasWeapon|CountThreat)\w*\s*\(', evidence, re.I): break
                # A return nested inside another condition does not skip every update.
                depth = 0; exits = False
                for tok in re.finditer(r'[{}]|\breturn\b', sc.m[c['start']:c['end']]):
                    if tok.group(0) == '{': depth += 1
                    elif tok.group(0) == '}': depth -= 1
                    elif depth == 0: exits = True
                # Ignore extra calls around the collected group: they may do custom threat evaluation.
                custom = [n for n in re.findall(r'\b(\w+)\s*\(', c['cond'])
                          if n != 'UnitGroupCount' and re.search(r'\b' + re.escape(n) + r'\s*\(\s*' + re.escape(var) + r'\b', c['cond'])]
                if custom: break
                if exits and re.search(r'Order|Issue', c['body']):
                    out.append(('FAIL', 'script line %d: defense in %s reacts to an unfiltered unit group (any enemy unit near a hall) and '
                                'returns from the update; ignore harmless units such as creep tumours, passive structures, workers and scouts, '
                                'and continue the remaining AI update. A documented exception is AI_DEFENSE_OK: %s :: <reason> in the design note'
                                % (sc.line(c['pos']), f['name'], f['name']), f['name']))
                break
    return out


def readiness_findings(src):
    sc = Script(src); out = []
    strength = re.compile(r'suppl|strength|combatvalue|combat_value|food|dps|power', re.I)
    for f in sc.funcs:
        if not re.search(r'wave|attack|assault', f['name'], re.I): continue
        bmask = sc.m[f['body_start'] + 1:f['end']]
        if not re.search(r'AbilityCommand\s*\(\s*"attack"', f['body'], re.I): continue
        if strength.search(f['body']): continue
        counts = set()
        for m in re.finditer(r'\b(\w+)\s*=\s*UnitGroupCount\s*\(\s*(\w+)', bmask):
            if re.search(r'scout|threat|worker|detect', m.group(1) + ' ' + m.group(2), re.I): continue
            following = f['body'][m.start():m.start() + 120]
            if re.match(r'\w+\s*=\s*UnitGroupCount\s*\(\s*UnitGroup\s*\(\s*"[^"]+"', following): continue
            counts.add(m.group(1))
        for c in sc.conditions():
            if c['func'] is not f: continue
            cond = unwrap(c['cond'])
            if re.search(r'threat|intrud|invader|defen|scout', cond + ' ' + c['body'][:80], re.I): continue
            hit = False
            # A count combined with a time limit can release the wave on timeout.
            timed = '&&' in cond and re.search(r'time|deadline|timeout|elapsed', cond, re.I)
            if timed: continue
            for t in split_logic(cond, '||') + split_logic(cond, '&&'):
                t = unwrap(t)
                m = re.fullmatch(r'(\w+)\s*(?:<|<=|>=|>)\s*(\w+)', t)
                if m and m.group(1) in counts and m.group(2) not in ('0', '1'): hit = True
                m = re.fullmatch(r'UnitGroupCount\s*\((.*)\)\s*(?:<|<=|>=|>)\s*(\w+)', t)
                if m and not re.search(r'scout|threat|worker|detect', m.group(1), re.I) \
                        and not re.match(r'\s*UnitGroup\s*\(\s*"[^"]+"', m.group(1)) \
                        and m.group(2) not in ('0', '1'): hit = True
            if hit and (re.fullmatch(r'\s*return(?:\s+(?:true|false))?\s*;\s*', c['body']) or re.search(r'AbilityCommand\s*\(\s*"attack"', c['body'])):
                out.append(('WARN', 'script line %d: %s decides attack readiness by raw unit count and shows no supply or strength measure; '
                            'use army strength in supply or combat value' % (sc.line(c['pos']), f['name'])))
                break
    return out


def context_scripts(c):
    """MapScript plus any separately packed Galaxy files; editor trigger code is used only if MapScript is empty."""
    files = getattr(c, 'files', {}) or {}
    out = []
    for name in sorted(files):
        if name.lower().endswith('.galaxy'):
            data = files[name]
            out.append(data.decode('utf-8', 'replace') if isinstance(data, bytes) else data)
    if not out and getattr(c, 'script', ''): out.append(c.script)
    if not any(x.strip() for x in out) and files.get('Triggers'):
        import xml.etree.ElementTree as ET
        try:
            root = ET.fromstring(files['Triggers'])
            out = ['\n'.join(html.unescape(x.text or '') for x in root.iter('ScriptCode'))]
        except ET.ParseError: pass
    mod = (getattr(c, 'manifest', {}) or {}).get('mod') or {}
    if mod.get('library') and mod.get('library_src'):
        root = os.path.abspath(os.path.join(HERE, '..', '..'))
        src = os.path.join(root, mod['library_src'])
        if any(('include "%s"' % mod['library']) in s for s in out) and os.path.isfile(src):
            with open(src, encoding='utf-8') as fh: out.append(fh.read())
    return out


def result(rows, ok):
    seen = []
    for r in rows:
        if r not in seen: seen.append(r)
    return seen[:60] or [('PASS', ok)]


def register():
    from checks import check

    @check('ai_unit_permissions', ['GEN-AI-05'], 'static')
    def ai_unit_permissions(c):
        """No AI faction loses a unit or its worker through conflicting faction permission entries."""
        rows = []
        for s in context_scripts(c):
            rows += permission_findings(s)
        return result(rows, 'no conflicting faction unit permissions found')

    @check('ai_logging', ['GEN-AI-16'], 'static')
    def ai_logging(c):
        """Periodic snapshot logging is not stopped by a fixed count."""
        rows = []
        for s in context_scripts(c): rows += logging_findings(s)
        return result(rows, 'no fixed limit on periodic snapshot logging found')

    @check('ai_defense_readiness', ['GEN-AI-07', 'GEN-AI-09'], 'static')
    def ai_defense_readiness(c):
        """Fail when defense reacts to every enemy unit near a hall and returns from the update (unless the design note documents AI_DEFENSE_OK); warn when attack readiness uses only raw unit counts."""
        rows = []
        for s in context_scripts(c): rows += defense_findings(s) + readiness_findings(s)
        import checks_ai_lessons as L
        ov = L.overrides(L.notes_of(c), 'AI_DEFENSE_OK')
        fixed = []
        for r in rows:
            why = L.overridden(ov, r[2]) if len(r) > 2 else None
            if r[0] == 'FAIL' and why:
                fixed.append(('PASS', r[1].split('. A documented')[0] + ': accepted by design note AI_DEFENSE_OK :: ' + why))
            else:
                fixed.append(r[:2])
        return result(fixed, 'no unfiltered defense return or count-only attack readiness found')

    @check('ai_timed_life_attack', ['GEN-AI-28'], 'static', kinds=('mission', 'ladder', 'mod'))
    def ai_timed_life_attack(c):
        """AI timed-life combat spawns receive dedicated attack orders."""
        import checks_ai_timed_life as T
        return T.check_map(c)


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(2)
    failed = False
    for path in sys.argv[1:]:
        with open(path, encoding='utf-8', errors='replace') as fh: source = fh.read()
        for fn in (permission_findings, logging_findings, defense_findings, readiness_findings):
            for row in fn(source):
                st, msg = row[0], row[1]
                print('%s %s: %s' % (st, os.path.basename(path), msg)); failed |= st == 'FAIL'
    sys.exit(1 if failed else 0)
else:
    # Imported by checks.py at its end, or directly by selftests.
    import checks as _checks  # noqa: F401
    if hasattr(_checks, 'check'):
        register()
