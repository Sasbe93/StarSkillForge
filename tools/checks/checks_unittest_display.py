#!/usr/bin/env python3
"""GEN-TEST-09: unit test maps show a compact, separate and readable on-screen result list.

  python3 tools/checks/checks_unittest_display.py <UnitTest.SC2Map|test.galaxy> [--mod <mod.SC2Mod>]

Static only: a screenshot or a layout description in the design note still verifies contrast, font size and the
rendered layout. Exit codes: 0 pass, 1 failure, 2 unreadable input.
"""
import argparse, ast, functools, html, operator, os, re, sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path[:0] = [HERE, os.path.join(ROOT, 'tools', 'lib')]
import check_unittest_coverage as UTC

MAX_LINE = 100
TITLE_SPACE = 40
SCREEN = (1920, 1080)
ANCHORS = {}
for _i, (_n, _x, _y) in enumerate([
    ('TopLeft', 0, 0), ('Top', .5, 0), ('TopRight', 1, 0),
    ('Left', 0, .5), ('Center', .5, .5), ('Right', 1, .5),
    ('BottomLeft', 0, 1), ('Bottom', .5, 1), ('BottomRight', 1, 1)]):
    ANCHORS['c_anchor' + _n] = (_x, _y)
    ANCHORS[str(_i)] = (_x, _y)

LEX = UTC.LEX
TYPES = {'int', 'fixed', 'string', 'text', 'bool', 'unit', 'point', 'playergroup', 'color', 'bank', 'trigger', 'timer'}



def lex(text):
    text = UTC.decode(text).lstrip(chr(0xFEFF))
    out, line = [], 1
    for m in LEX.finditer(text):
        t = m.group(0)
        if not t.isspace() and not t.startswith('//') and not t.startswith('/*'):
            out.append((t, line))
        line += t.count(chr(10))
    return out


OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
       ast.Div: lambda a, b: int(a / b) if b else None}


def join(ts):
    return ''.join(ts)


def ident(t):
    return bool(re.match(r'[A-Za-z_]\w*$', t))


class Chunk:
    def __init__(self, file, name, ts, body, params=()):
        self.file, self.name, self.ts, self.body = file, name, ts, body
        self.params = list(params)
        self.id = '%s:%s:%d' % (file, name or '<global>', ts[0][1] if ts else 0)
        self.local = set(self.params)
        self.stmts = []

    def key(self, ts):
        if not ts:
            return ''
        k = join(ts)
        if ts[0] in self.local:
            return self.id + '/' + k
        return k


def split_args(ts):
    args, cur, depth = [], [], 0
    for t in ts:
        if t == ',' and depth == 0:
            args.append(cur); cur = []
            continue
        if t in ('(', '['):
            depth += 1
        elif t in (')', ']'):
            depth -= 1
        cur.append(t)
    if cur or args:
        args.append(cur)
    return args


def chunks_of(file, tokens):
    out, i = [], 0
    while i < len(tokens):
        start = i
        while i < len(tokens) and tokens[i][0] not in (';', '{'):
            i += 1
        if i >= len(tokens):
            break
        if tokens[i][0] == ';':
            part = tokens[start:i + 1]
            out.append(Chunk(file, None, part, part[:-1]))
            i += 1
            continue
        head = [t for t, _ in tokens[start:i]]
        body_start = i + 1
        depth = 1
        i += 1
        while i < len(tokens) and depth:
            if tokens[i][0] == '{':
                depth += 1
            elif tokens[i][0] == '}':
                depth -= 1
            i += 1
        part = tokens[start:i]
        if '(' in head and head[0] != 'struct':
            p = head.index(')') if ')' in head else len(head)
            params = []
            for a in split_args(head[head.index('(') + 1:p]):
                if len(a) >= 2:
                    base = a[:a.index('[')] if '[' in a else a
                    params.append(base[-1])
            out.append(Chunk(file, head[head.index('(') - 1], part, tokens[body_start:i - 1], params))
        else:
            out.append(Chunk(file, None, part, []))
    return out


class Stmt:
    def __init__(self, ts, line, stack, owner, index):
        self.ts, self.line, self.stack, self.owner, self.index = ts, line, list(stack), owner, index
        self.loc = '%s:%d' % (owner.file, line)
        self.calls = []
        for i, t in enumerate(ts[:-1]):
            if ident(t) and ts[i + 1] == '(':
                depth, j = 1, i + 2
                while j < len(ts) and depth:
                    if ts[j] == '(':
                        depth += 1
                    elif ts[j] == ')':
                        depth -= 1
                    j += 1
                if depth == 0:
                    self.calls.append((t, split_args(ts[i + 2:j - 1]), i))
        self.lhs, self.rhs, self.op = None, None, None
        depth = 0
        for i, t in enumerate(ts):
            if t in ('(', '['):
                depth += 1
            elif t in (')', ']'):
                depth -= 1
            elif t == '=' and depth == 0:
                prev = ts[i - 1] if i else ''
                nxt = ts[i + 1] if i + 1 < len(ts) else ''
                if prev in ('!', '=', '<', '>', '+', '-', '*', '/') or nxt == '=':
                    if prev == '+' and nxt != '=':
                        lhs = ts[:i - 1]
                        self.lhs, self.rhs, self.op = clean_lhs(lhs), ts[i + 1:], '+='
                        break
                    continue
                self.lhs, self.rhs, self.op = clean_lhs(ts[:i]), ts[i + 1:], '='
                break


def clean_lhs(lhs):
    # Remove declaration types and inline conditions before assignments.
    if not lhs:
        return None
    end = len(lhs)
    start = end - 1
    if lhs[-1] == ']':
        depth = 0
        while start >= 0:
            if lhs[start] == ']':
                depth += 1
            elif lhs[start] == '[':
                depth -= 1
                if depth == 0:
                    break
            start -= 1
        start -= 1
    if start < 0 or not ident(lhs[start]):
        return None
    return lhs[start:end]


def make_statements(ch):
    stack, cur = [], []
    tokens = ch.body
    owner = ch
    for i, (t, _) in enumerate(ch.body):
        if t in TYPES and i + 1 < len(ch.body) and ident(ch.body[i + 1][0]) and ch.name:
            ch.local.add(ch.body[i + 1][0])

    def flush():
        if cur:
            owner.stmts.append(Stmt([t for t, _ in cur], cur[0][1], stack, owner, len(owner.stmts)))
            cur.clear()

    last_condition = []
    for t, line in tokens:
        if t == '{':
            cond = [x for x, _ in cur]
            if cond and cond[0] == 'else':
                cond = ['else'] + last_condition + cond[1:]
            elif cond and cond[0] == 'if':
                last_condition = cond
            stack.append(cond)
            cur.clear()
        elif t == '}':
            flush()
            if stack:
                stack.pop()
        elif t == ';':
            # for (init; condition; step) contains semicolons inside parentheses.
            depth = sum(1 if x == '(' else -1 if x == ')' else 0 for x, _ in cur)
            if depth > 0 and cur and cur[0][0] == 'for':
                cur.append((t, line))
                continue
            flush()
        else:
            cur.append((t, line))
    flush()


def numeric(ts, constants, seen=()):
    if not ts:
        return None
    parts = []
    for t in ts:
        if ident(t):
            if t not in constants or t in seen:
                return None
            v = numeric(constants[t], constants, seen + (t,))
            if v is None:
                return None
            parts.append(str(v))
        elif re.match(r'^\d+(?:\.\d+)?$', t) or t in ('+', '-', '*', '/', '(', ')', '.'):
            parts.append(t)
        else:
            return None

    def ev(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.UAdd, ast.USub)):
            v = ev(n.operand)
            return None if v is None else (-v if isinstance(n.op, ast.USub) else v)
        if isinstance(n, ast.BinOp) and type(n.op) in OPS:
            a, b = ev(n.left), ev(n.right)
            if a is None or b is None:
                return None
            return OPS[type(n.op)](a, b)
        return None
    try:
        return ev(ast.parse(' '.join(parts), mode='eval').body)
    except (SyntaxError, ValueError, ZeroDivisionError):
        return None


def rect(obj, width, height):
    if obj.get('relative'):
        return None
    vals = [obj.get(k) for k in ('w', 'h', 'x', 'y')]
    a = ANCHORS.get(join(obj.get('anchor') or []))
    if any(v is None for v in vals) or a is None:
        return None
    w, h, x, y = vals
    # Galaxy offsets increase to the right and downward.
    left = (width - w) * a[0] + x
    top = (height - h) * a[1] + y
    return (left, top, left + w, top + h)


def overlap(a, b):
    return min(a[2], b[2]) - max(a[0], b[0]) > 0 and min(a[3], b[3]) - max(a[1], b[1]) > 0


def fmt(r):
    return '[' + ', '.join('%g' % v for v in r) + ']'


COLOR = re.compile(r'</?c(?:olor)?(?:\s[^>]*)?>', re.I)


def plain(s):
    return COLOR.sub('', s)


def unquote(t):
    if len(t) >= 2 and t[0] == '"' and t[-1] == '"':
        return t[1:-1].replace('\\n', '\n').replace('\\r', '\n').replace('\\"', '"').replace('\\\\', '\\')
    return t


def normalized(s):
    return re.sub(r'<n\s*/?>', '\n', plain(s), flags=re.I)


@functools.lru_cache(maxsize=1)
def runtime_chunks():
    p = os.path.join(ROOT, 'tools', 'lib', 'sc2forge', 'galaxy_runtime.galaxy')
    with open(p, encoding='utf8') as f:
        return frozenset(tuple(t for t, _ in c.ts) for c in chunks_of(p, lex(f.read())) if c.name)


def script_texts(files):
    out = []
    for n, b in sorted(UTC.norm(files).items()):
        if n.lower().endswith('.galaxy'):
            out.append((n, UTC.decode(b)))
    return out


def localized(files):
    out = {}
    for n, b in UTC.norm(files).items():
        if n.lower().endswith('gamestrings.txt'):
            for line in UTC.decode(b).splitlines():
                if '=' in line:
                    k, v = line.split('=', 1)
                    out[k] = v.replace('\\n', '\n')
    return out

RESULT_PASS = re.compile(r'\[\s*PASS(?:ED)?\s*\]|^\s*PASS(?:ED)?\b', re.I)
RESULT_FAIL = re.compile(r'\[\s*FAIL(?:ED|URE)?\s*\]|^\s*FAIL(?:ED)?\b', re.I)
SUMMARY = re.compile(r'\bPASS(?:ED)?\b.*\bFAIL(?:ED)?\b|\bFAIL(?:ED)?\b.*\bPASS(?:ED)?\b', re.I | re.S)


def features(s):
    x = normalized(s)
    f = set()
    for line in x.splitlines() or [x]:
        bracket = bool(re.search(r'\[\s*(?:PASS|PASSED|FAIL|FAILED|FAILURE)\s*\]', line, re.I))
        summary = bool(SUMMARY.search(line)) and not bracket
        if not summary:
            if re.search(r'\[\s*PASS(?:ED)?\s*\]', line, re.I) or re.search(r'(?:^|\s)PASS(?:ED)?(?:\s|:|$)', line):
                f.add('pass')
            if re.search(r'\[\s*FAIL(?:ED|URE)?\s*\]', line, re.I) or re.search(r'(?:^|\s)FAIL(?:ED)?(?:\s|:|$)', line):
                f.add('fail')
        if len(line.strip()) > MAX_LINE:
            f.add('long')
        if re.search(r'\bexpected\b', line, re.I) and re.search(r'\b(?:measured|actual)\b', line, re.I):
            f.add('details')
    if re.search(r'\bexpected\b', x, re.I) and re.search(r'\b(?:measured|actual)\b', x, re.I):
        f.add('details')
    return f


class Value:
    def __init__(self, variants=('',), flags=(), literal=True):
        self.variants = list(dict.fromkeys(variants))[:8]
        self.flags = set(flags)
        self.literal = literal

    def updated(self):
        for v in self.variants:
            self.flags.update(features(v))
        return self


def union(values):
    values = list(values)
    if not values:
        return Value((), (), False)
    variants, flags = [], set()
    for v in values:
        variants.extend(v.variants)
        flags.update(v.flags)
    return Value(variants, flags, all(v.literal for v in values))


def concat(a, b):
    return Value([x + y for x in a.variants for y in b.variants], a.flags | b.flags, True).updated()


def signature(v):
    return (tuple(sorted(v.variants)), tuple(sorted(v.flags)))


def failure_condition(cond):
    s = join(cond)
    if not s:
        return False
    if cond[0] == 'else':
        inner = cond[1:]
        # else if ... carries its own condition after the previous one is uncommon here.
        if 'if' in inner:
            return failure_condition(inner[inner.index('if'):])
        if failure_condition(inner):
            return False
        return bool(re.search(r'(?i)(ok|pass|passed|success|succeeded)', join(inner)))
    if cond[0] != 'if':
        return False
    body = join(cond[1:])
    if re.search(r'(?i)FAIL', body):
        if re.search(r'!=', body) and re.search(r'(?i)FAIL', body):
            return False
        return True
    if re.search(r'(?i)!\s*\(?\w*(ok|pass|passed|success|succeeded)\w*', body):
        return True
    if re.search(r'(?i)(ok|pass|passed|success|succeeded)\w*==false', body):
        return True
    return False


def in_failure(s):
    if any(failure_condition(c) for c in s.stack):
        return True
    ts = s.ts
    if ts and ts[0] == 'if' and len(ts) > 1 and ts[1] == '(':
        depth = 0
        for i in range(1, len(ts)):
            if ts[i] == '(':
                depth += 1
            elif ts[i] == ')':
                depth -= 1
                if depth == 0:
                    return failure_condition(ts[:i + 1])
    return False


class Analyzer:
    def __init__(self, files, mod=None, all_code=False):
        self.files = UTC.norm(files)
        self.strings = localized(self.files)
        excluded = set(runtime_chunks())
        if mod is not None:
            excluded.update(tuple(t for t, _ in c.ts)
                            for n, text in script_texts(UTC.load(mod))
                            for c in chunks_of(n, lex(text)))
        self.chunks = []
        texts = script_texts(self.files)
        if not texts and 'Triggers' in self.files:
            try:
                root = ET.fromstring(UTC.decode(self.files['Triggers']))
                code = '\n'.join(html.unescape(e.text or '') for e in root.iter('ScriptCode'))
                texts = [('Triggers', code)]
            except ET.ParseError as e:
                raise UTC.InputError('Triggers is not valid XML: %s' % e)
        for n, text in texts:
            for c in chunks_of(n, lex(text)):
                if c.ts and tuple(t for t, _ in c.ts) in excluded:
                    continue
                make_statements(c)
                self.chunks.append(c)
        self.functions = {c.name: c for c in self.chunks if c.name}
        self.constants = {}
        for c in self.chunks:
            for s in c.stmts:
                if s.ts and s.ts[0] == 'const' and s.lhs:
                    self.constants[join(s.lhs)] = s.rhs
        self.all_code = all_code
        self.findings = []

    def fail(self, loc, msg, fix):
        m = 'GEN-TEST-09 %s: %s. Fix: %s' % (loc, msg, fix)
        if ('FAIL', m) not in self.findings:
            self.findings.append(('FAIL', m))

    def relevant(self):
        seeds = set()
        for c in self.chunks:
            for t, _ in c.ts:
                if t.startswith('"'):
                    f = features(unquote(t))
                    if f & {'pass', 'fail', 'details'}:
                        seeds.add(c.id)
                        break
        if not seeds:
            return list(self.chunks)
        chosen = set(seeds)
        chosen.update(c.id for c in self.chunks if c.name is None)
        changed = True
        while changed:
            changed = False
            used = set()
            for c in self.chunks:
                if c.id not in chosen:
                    continue
                if c.name is None:
                    continue
                for t, _ in c.ts:
                    if ident(t):
                        used.add(t)
                for s in c.stmts:
                    for name, _, _ in s.calls:
                        target = self.functions.get(name)
                        if target and target.id not in chosen:
                            chosen.add(target.id); changed = True
            # Include functions that build or update the panels used by the test display.
            for c in self.chunks:
                if c.id in chosen:
                    continue
                writes = set()
                for s in c.stmts:
                    if s.lhs and s.rhs and any(x in s.rhs for x in (
                        'DialogCreate', 'DialogLastCreated', 'DialogControlCreate', 'DialogControlLastCreated',
                        'BoardCreate', 'BoardLastCreated')):
                        writes.add(s.lhs[0])
                if writes & used:
                    chosen.add(c.id); changed = True
                    continue
                for s in c.stmts:
                    if any(name in ('DialogSetTitle', 'DialogControlSetPropertyAsText', 'BoardItemSetText')
                           and args and args[0] and args[0][0] in used for name, args, _ in s.calls):
                        # Only add display updaters if they are dedicated: avoid pulling unrelated mod callbacks.
                        if c.name and any(x in c.name.lower() for x in ('test', 'ut_', 'hud', 'summary', 'result')):
                            chosen.add(c.id); changed = True
                            break
        return [c for c in self.chunks if c.id in chosen]

    def run(self):
        active = self.chunks if self.all_code else self.relevant()
        active_ids = {c.id for c in active}
        # When a test's own UI is created in initialization, include dialog setup functions that share its names.
        layout(self, active, active_ids)
        self.texts(active)
        return self.findings or [('PASS', 'GEN-TEST-09 unit test display uses separate panels and compact result output '
                                      '(static; verify the rendered layout with a screenshot or design note)')]

    def expression(self, ts, ch, env, depth=0):
        if not ts or depth > 30:
            return Value((), (), False)
        # Split top-level concatenation.
        level, start, parts = 0, 0, []
        for i, t in enumerate(ts):
            if t in ('(', '['):
                level += 1
            elif t in (')', ']'):
                level -= 1
            elif t == '+' and level == 0:
                parts.append(ts[start:i]); start = i + 1
        if parts:
            parts.append(ts[start:])
            vals = [self.expression(p, ch, env, depth + 1) for p in parts]
            out = vals[0]
            for v in vals[1:]:
                out = concat(out if out.variants else Value(['']), v if v.variants else Value(['']))
            return out
        if ts[0] == '(' and ts[-1] == ')':
            return self.expression(ts[1:-1], ch, env, depth + 1)
        if len(ts) == 1 and ts[0].startswith('"'):
            return Value([unquote(ts[0])]).updated()
        if len(ts) >= 3 and ident(ts[0]) and ts[1] == '(' and ts[-1] == ')':
            name = ts[0]
            args = split_args(ts[2:-1])
            if name in ('StringToText', 'TextToString', 'StringExternal') and len(args) == 1:
                if name == 'StringExternal' and len(args[0]) == 1:
                    key = unquote(args[0][0])
                    if key in self.strings:
                        return Value([self.strings[key]]).updated()
                return self.expression(args[0], ch, env, depth + 1)
            if name in ('TextExpressionAssemble',):
                return Value([''])
            if name in self.functions and name in self.returns:
                # Use arguments to recognize returned helper text where possible.
                return self.returns[name]
            # Preserve text arguments passed through custom formatting helpers.
            vals = [self.expression(a, ch, env, depth + 1) for a in args]
            flags = set().union(*(v.flags for v in vals)) if vals else set()
            if name in ('StringSub',):
                # A truncated string is bounded only when constant limits are known.
                if len(args) == 3:
                    a, b = numeric(args[1], self.constants), numeric(args[2], self.constants)
                    if a is not None and b is not None and 0 < b - a + 1 <= MAX_LINE:
                        flags.discard('long'); flags.discard('accum')
            return Value(['?'], flags, False)
        key = ch.key(ts)
        if key in env:
            return env[key]
        if key in self.env:
            return self.env[key]
        # Composite expressions: retain text flags from referenced values.
        flags = set()
        for i, t in enumerate(ts):
            if t.startswith('"'):
                flags.update(features(unquote(t)))
        return Value(['?'], flags, False)

    def texts(self, active):
        self.env = {}
        self.params = {}
        self.returns = {}
        snapshots = {}

        def getenv(ch):
            e = dict(self.env)
            for p in ch.params:
                k = ch.id + '/' + p
                e[k] = self.params.get(k, Value((), (), False))
            for p in ch.local - set(ch.params):
                e[ch.id + '/' + p] = Value((), (), False)
            return e

        for iteration in range(5):
            changed = False

            def store(table, key, value):
                nonlocal changed
                old = table.get(key)
                new = union([old, value]) if old is not None else value
                if old is None or signature(old) != signature(new):
                    table[key] = new
                    changed = True

            for ch in active:
                e = getenv(ch)
                for s in ch.stmts:
                    snapshots[(ch.id, s.index)] = dict(e) if s.calls else None
                    for name, args, pos in s.calls:
                        target = self.functions.get(name)
                        if target and not (pos > 0 and s.ts[pos - 1] in TYPES):
                            for p, a in zip(target.params, args):
                                v = self.expression(a, ch, e)
                                if v.flags or any(x and x != '?' for x in v.variants):
                                    store(self.params, target.id + '/' + p, v)
                    if s.lhs and s.rhs is not None:
                        k = ch.key(s.lhs)
                        v = self.expression(s.rhs, ch, e)
                        old = e.get(k)
                        if s.op == '+=' or (s.rhs and len(s.rhs) > len(s.lhs) and
                                            s.rhs[:len(s.lhs)] == s.lhs and s.rhs[len(s.lhs)] == '+'):
                            base = old or Value()
                            if s.op == '+=':
                                v = concat(base if base.variants else Value(), v if v.variants else Value())
                            if any(t.startswith('"') or (ident(t) and t in self.string_names) for t in s.rhs):
                                v = Value(v.variants, set(v.flags) | {'accum'}, v.literal)
                            # Avoid unbounded growth of accumulated literal variants.
                            if 'accum' in v.flags:
                                v = Value([x[:MAX_LINE * 4] for x in v.variants], v.flags, v.literal)
                        # Track local flow. Keep both possibilities after conditional assignments.
                        if s.stack and old is not None and old.variants and k in e and s.lhs[0] not in TYPES:
                            initialized = k in e and (old.variants or old.flags)
                            e[k] = union([old, v]) if initialized else v
                        else:
                            e[k] = v
                        if s.lhs[0] not in ch.local:
                            store(self.env, k, v)
                    if s.ts and s.ts[0] == 'return' and ch.name:
                        v = self.expression(s.ts[1:], ch, e)
                        if v.flags or any(x and x != '?' for x in v.variants):
                            store(self.returns, ch.name, v)
            if not changed:
                break

        # A helper that is only called for failures may show one short failure detail.
        callers = {c.name: [] for c in self.chunks if c.name}
        for ch in active:
            for s in ch.stmts:
                for name, args, pos in s.calls:
                    if name in callers and not (pos > 0 and s.ts[pos - 1] in TYPES):
                        callers[name].append((ch, s))
        failure_helpers = set()
        for _ in range(4):
            for name, calls in callers.items():
                if calls and all(in_failure(s) or ch.name in failure_helpers for ch, s in calls):
                    failure_helpers.add(name)

        self.debug_messages = []
        for ch in active:
            for s in ch.stmts:
                e = snapshots.get((ch.id, s.index)) or {}
                failed = in_failure(s) or ch.name in failure_helpers
                for name, args, pos in s.calls:
                    idx = None
                    message = False
                    if name == 'UIDisplayMessage' and len(args) >= 3:
                        idx, message = 2, True
                    elif name == 'libNtve_gf_UIErrorMessage' and len(args) >= 2:
                        idx, message = 1, True
                    elif name == 'DialogSetTitle' and len(args) >= 2:
                        idx = 1
                    elif name == 'DialogControlSetPropertyAsText' and len(args) >= 4:
                        if join(args[1]) in ('c_triggerControlPropertyText', '1'):
                            idx = 3
                    elif name == 'BoardItemSetText' and len(args) >= 4:
                        idx = 3
                    elif name == 'BoardTitleSetText' and len(args) >= 2:
                        idx = 1
                    elif name == 'BoardCreate' and len(args) >= 3:
                        idx = 2
                    elif name in ('TextTagCreate', 'TextTagSetText') and args:
                        idx = 0 if name == 'TextTagCreate' else 1
                        if idx >= len(args):
                            idx = None
                    elif name == 'libNtve_gf_DisplayScreenLabel' and len(args) >= 2:
                        idx = 1
                    elif name == 'libNtve_gf_CreateDialogItemLabel' and len(args) >= 7:
                        idx = 6
                    if idx is None:
                        continue
                    v = self.expression(args[idx], ch, e)
                    flags = set(v.flags)
                    if message:
                        if flags & {'pass', 'fail', 'details'}:
                            self.fail(s.loc, '%s sends per-check results to the message area' % name,
                                      'show a bounded compact list (check ID, PASS/FAIL, short label) in a dialog or board; '
                                      'write full measured values only to the bank or log')
                        area = join(args[1]) if name == 'UIDisplayMessage' else 'c_messageAreaError'
                        self.debug_messages.append((s.loc, area))
                    else:
                        if 'details' in flags and not failed:
                            self.fail(s.loc, '%s displays full expected and measured values on screen' % name,
                                      'keep full values in the bank or log; show only the check ID, PASS/FAIL and a short label, '
                                      'with at most one short detail line for a failure')
                    if 'long' in flags:
                        self.fail(s.loc, '%s displays a line longer than %d characters' % (name, MAX_LINE),
                                  'shorten the on-screen text or wrap it into short lines')
                    if 'accum' in flags:
                        # Paged text can be assembled from an empty string; flag only variables never reset.
                        accum_keys = [ch.key([t]) for t in args[idx] if ident(t)]
                        if any(k in self.unbounded for k in accum_keys) or not getattr(self, '_accum_checked', False):
                            if getattr(self, '_direct_accum', None) and any(
                                    (ch.id, t) in self._direct_accum for t in args[idx] if ident(t)):
                                self.fail(s.loc, '%s displays text that keeps accumulating results' % name,
                                          'reset and rebuild a bounded page, or use scrolling or paging controls')

        self.message_layout()

def layout(a, active, active_ids):
    objects = []
    bindings = {}
    last = {'dialog': None, 'control': None, 'board': None}

    def num(ts):
        return numeric(ts, a.constants)

    def create(kind, ch, s, **kw):
        o = dict(kind=kind, id=len(objects), loc=s.loc, title=False, parent=None, **kw)
        objects.append(o)
        last[kind] = o
        return o

    creators = {
        'DialogCreate': 'dialog',
        'DialogControlCreate': 'control',
        'DialogControlCreateFromTemplate': 'control',
        'BoardCreate': 'board',
    }
    lasts = {'DialogLastCreated': 'dialog', 'DialogControlLastCreated': 'control', 'BoardLastCreated': 'board'}

    def refs(ts, ch):
        if not ts:
            return []
        if len(ts) == 3 and ts[0] in lasts and ts[1:] == ['(', ')']:
            o = last[lasts[ts[0]]]
            return [o] if o else []
        return list(bindings.get(ch.key(ts), []))

    def bind(k, objs):
        bindings[k] = list(objs)

    def anchor(ts):
        if len(ts) == 1:
            if ts[0] in ANCHORS:
                return ts
            v = num(ts)
            if v is not None:
                return [str(int(v))]
        v = num(ts)
        return [str(int(v))] if v is not None else ts

    def handle_create(ch, s, name, args):
        kind = creators[name]
        if kind == 'dialog' and len(args) >= 5:
            return create('dialog', ch, s, w=num(args[0]), h=num(args[1]), anchor=anchor(args[2]),
                          x=num(args[3]), y=num(args[4]))
        if kind == 'control' and len(args) >= 2:
            parents = refs(args[0], ch)
            o = create('control', ch, s, w=None, h=None, anchor=None, x=None, y=None,
                       label=join(args[1]) in ('c_triggerControlTypeLabel', '1'))
            o['parent'] = parents[0] if parents else None
            return o
        if kind == 'board' and len(args) >= 2:
            return create('board', ch, s, w=None, h=None, anchor=None, x=None, y=None,
                          rows=num(args[1]))
        return None

    for ch in active:
        last = {'dialog': None, 'control': None, 'board': None}
        for s in ch.stmts:
            created = None
            for name, args, pos in s.calls:
                if name in creators:
                    o = handle_create(ch, s, name, args)
                    if o is not None:
                        created = o
                elif name == 'libNtve_gf_DisplayScreenLabel' and len(args) >= 8:
                    k = 'screenlabel/' + ch.key(args[0])
                    existing = bindings.get(k)
                    vals = dict(w=num(args[3]), h=num(args[4]), anchor=anchor(args[5]),
                                x=num(args[6]), y=num(args[7]))
                    if existing:
                        existing[0].update(vals)
                    else:
                        bind(k, [create('dialog', ch, s, **vals)])
                elif name == 'libNtve_gf_CreateDialogItemLabel' and len(args) >= 7:
                    parents = refs(args[0], ch)
                    o = create('control', ch, s, w=num(args[1]), h=num(args[2]), anchor=anchor(args[3]),
                               x=num(args[4]), y=num(args[5]), label=True)
                    o['parent'] = parents[0] if parents else None
                    created = o
                elif name == 'DialogSetPosition' and len(args) == 4:
                    for o in refs(args[0], ch):
                        o.update(anchor=anchor(args[1]), x=num(args[2]), y=num(args[3]), relative=False)
                elif name == 'DialogSetSize' and len(args) == 3:
                    for o in refs(args[0], ch):
                        o.update(w=num(args[1]), h=num(args[2]))
                elif name == 'DialogSetTitle' and len(args) == 2:
                    for o in refs(args[0], ch):
                        empty = join(args[1]) in ('StringToText("")', '""', 'StringToText()')
                        o['title'] = not empty
                elif name in ('DialogSetPositionRelative', 'DialogSetPositionRelativeToUnit',
                              'DialogSetPositionRelativeToUnitWithAnchor') and args:
                    for o in refs(args[0], ch):
                        o['relative'] = True
                elif name == 'DialogSetFullscreen' and len(args) == 2 and join(args[1]) == 'true':
                    for o in refs(args[0], ch):
                        o.update(w=SCREEN[0], h=SCREEN[1], anchor=['c_anchorTopLeft'], x=0, y=0, relative=False)
                elif name == 'DialogControlSetSize' and len(args) == 4:
                    for o in refs(args[0], ch):
                        o.update(w=num(args[2]), h=num(args[3]))
                elif name == 'DialogControlSetPosition' and len(args) == 5:
                    for o in refs(args[0], ch):
                        o.update(anchor=anchor(args[2]), x=num(args[3]), y=num(args[4]), relative=False)
                elif name == 'DialogControlSetFullDialog' and len(args) == 3 and join(args[2]) == 'true':
                    for o in refs(args[0], ch):
                        p = o.get('parent')
                        if p:
                            o.update(w=p['w'], h=p['h'], anchor=['c_anchorTopLeft'], x=0, y=0, relative=False)
                elif name == 'DialogControlSetPositionRelative' and args:
                    for o in refs(args[0], ch):
                        o['relative'] = True
                elif name == 'BoardSetAnchor' and len(args) == 4:
                    for o in refs(args[0], ch):
                        o.update(anchor=anchor(args[1]), x=num(args[2]), y=num(args[3]))
                elif name in ('DialogDestroy', 'DialogControlDestroy', 'BoardDestroy') and args:
                    for o in refs(args[0], ch):
                        o['destroyed_later'] = True
            if s.lhs and s.rhs is not None:
                k = ch.key(s.lhs)
                if created is not None:
                    bindings[k] = [created]
                elif len(s.rhs) == 3 and s.rhs[0] in lasts:
                    o = last[lasts[s.rhs[0]]]
                    if o is not None:
                        bindings[k] = [o]
                else:
                    r = refs(s.rhs, ch)
                    if r:
                        bindings[k] = r

    a.objects = objects
    dialogs = [o for o in objects if o['kind'] == 'dialog']
    for i, x in enumerate(dialogs):
        rx = rect(x, *SCREEN)
        if rx is None:
            continue
        for y in dialogs[i + 1:]:
            ry = rect(y, *SCREEN)
            if ry is not None and overlap(rx, ry):
                a.fail(y['loc'], 'dialog overlaps the dialog at %s on the 1920x1080 reference screen (%s and %s)' %
                       (x['loc'], fmt(ry), fmt(rx)),
                       'move the summary and result panels into separate areas with a gap between them')

    boards = [o for o in objects if o['kind'] == 'board']
    for i, x in enumerate(boards):
        if x['anchor'] is None or x['x'] is None or x['y'] is None:
            continue
        for y in boards[i + 1:]:
            if y['anchor'] is not None and ANCHORS.get(join(x['anchor'])) == ANCHORS.get(join(y['anchor'])) \
                    and x['x'] == y['x'] and x['y'] == y['y']:
                a.fail(y['loc'], 'board uses the same position as the board at %s' % x['loc'],
                       'place the summary and result boards in separate areas with a gap between them')
        for d in dialogs:
            if d['anchor'] is not None and ANCHORS.get(join(x['anchor'])) == ANCHORS.get(join(d['anchor'])) \
                    and None not in (d['x'], d['y'], d['w'], d['h']):
                # Same anchor: compare the board's anchor point with the dialog extent.
                an = ANCHORS.get(join(d['anchor']))
                if an:
                    bx, by = x['x'], x['y']
                    dl, dt = d['x'] - d['w'] * an[0], d['y'] - d['h'] * an[1]
                    if dl <= bx < dl + d['w'] and dt <= by < dt + d['h']:
                        a.fail(x['loc'], 'board anchor lies inside the dialog at %s' % d['loc'],
                               'place the board and the dialog in separate areas with a gap between them')

    labels = [o for o in objects if o['kind'] == 'control' and o.get('label') and o.get('parent')]
    for i, x in enumerate(labels):
        p = x['parent']
        if p['w'] is None or p['h'] is None:
            continue
        rx = rect(x, p['w'], p['h'])
        if rx is None:
            continue
        if p['title'] and overlap(rx, (0, 0, p['w'], TITLE_SPACE)):
            a.fail(x['loc'], 'label %s enters the %d-pixel area reserved for the title of the dialog at %s' %
                   (fmt(rx), TITLE_SPACE, p['loc']),
                   'put the summary and the results in separate dialogs, or start the label below the title with a gap')
        if rx[0] < 0 or rx[1] < 0 or rx[2] > p['w'] or rx[3] > p['h']:
            a.fail(x['loc'], 'label %s extends outside its dialog at %s' % (fmt(rx), p['loc']),
                   'resize or move the label so that all text stays inside its panel')
        for y in labels[i + 1:]:
            if y['parent'] is p:
                ry = rect(y, p['w'], p['h'])
                if ry is not None and overlap(rx, ry):
                    a.fail(y['loc'], 'label overlaps the label at %s in the same dialog' % x['loc'],
                           'place the labels in separate areas with a gap between them')


def message_layout(a):
    # Debug messages are rendered across the upper part of the screen.
    debug = [(loc, area) for loc, area in a.debug_messages
             if area in ('c_messageAreaDebug', '7', 'c_messageAreaAll', '0')]
    if not debug:
        return
    for o in a.objects:
        if o['kind'] != 'dialog':
            continue
        r = rect(o, *SCREEN)
        if r is not None and r[1] < 300 and r[3] > 0:
            a.fail(o['loc'], 'dialog in the upper screen area can cover messages sent by the message call at %s' % debug[0][0],
                   'remove the debug/all-area messages and use separate dialogs, or move the dialog away from the message area')


Analyzer.message_layout = message_layout


def is_unit_test(path, files):
    name = os.path.basename(os.path.normpath(path or ''))
    if re.search(r'unit[\s_-]*test', name, re.I):
        return True
    files = UTC.norm(files)
    docname = ''
    for n, v in localized(files).items():
        if n == 'DocInfo/Name':
            docname = v
    if re.search(r'unit[\s_-]*test', docname, re.I):
        return True
    text = '\n'.join(t for _, t in script_texts(files))
    strings = [plain(unquote(m.group(0))) for m in UTC.LEX.finditer(text) if m.group(0).startswith('"')]
    has_pass = any(re.search(r'\[\s*PASS\s*\]|^\s*PASS\s*$', s) for s in strings)
    has_fail = any(re.search(r'\[\s*FAIL\s*\]|^\s*FAIL\s*$', s) for s in strings)
    return bool(has_pass and has_fail and re.search(r'\bBankValueSetFrom\w*\s*\(', text))


def check_files(files, mod=None, all_code=False):
    a = Analyzer(files, mod=mod, all_code=all_code)
    prepare_accumulation(a)
    return a.run()


def prepare_accumulation(a):
    """Find text variables that only grow and are displayed without rebuilding a bounded page."""
    names = set()
    appended, reset = set(), set()
    for ch in a.chunks:
        for i, (t, _) in enumerate(ch.body):
            if t in ('string', 'text') and i + 1 < len(ch.body):
                names.add(ch.body[i + 1][0])
        for p in ch.params:
            names.add(p)
    a.string_names = names
    for ch in a.chunks:
        for s in ch.stmts:
            if not s.lhs or s.rhs is None:
                continue
            k = ch.key(s.lhs)
            if s.lhs[0] not in names:
                continue
            grows = s.op == '+=' or (len(s.rhs) > len(s.lhs) and s.rhs[:len(s.lhs)] == s.lhs
                                     and s.rhs[len(s.lhs)] == '+')
            if grows:
                appended.add(k)
            elif join(s.rhs) in ('""', 'StringToText("")') or not (
                    len(s.ts) > 1 and s.ts[0] in ('string', 'text')):
                reset.add(k)
            elif join(s.rhs) not in ('""',):
                # Declaration with an initial nonempty value.
                pass
    a.unbounded = appended - reset
    direct = set()
    for ch in a.chunks:
        for t, _ in ch.body:
            if ident(t) and ch.key([t]) in a.unbounded:
                direct.add((ch.id, t))
    a._direct_accum = direct
    a._accum_checked = True

    # Propagate unbounded accumulation into helper display parameters and aliases.
    changed = True
    rounds = 0
    while changed and rounds < 5:
        changed = False
        rounds += 1
        for ch in a.chunks:
            for s in ch.stmts:
                pairs = []
                if s.lhs and s.rhs and s.op == '=':
                    for t in s.rhs:
                        if (ch.id, t) in a._direct_accum:
                            pairs.append((ch.id, s.lhs[0]))
                for name, args, pos in s.calls:
                    target = a.functions.get(name)
                    if target:
                        for p, arg in zip(target.params, args):
                            if any((ch.id, t) in a._direct_accum for t in arg):
                                pairs.append((target.id, p))
                for pair in pairs:
                    if pair not in a._direct_accum:
                        a._direct_accum.add(pair); changed = True


def rows_for(test, mod=None):
    try:
        files = UTC.load(test)
        if not script_texts(files) and 'Triggers' not in UTC.norm(files):
            if isinstance(test, str) and test.lower().endswith('.json'):
                return [('PASS', 'GEN-TEST-09 JSON test data has no on-screen script; run the check on the built unit test map')]
            raise UTC.InputError('no Galaxy script found in the unit test')
        return check_files(files, mod=mod)
    except Exception as e:
        return [('FAIL', 'GEN-TEST-09 cannot check unit test display: %s. Fix: pass a readable unit test map or Galaxy script' % e)]


def check_map(c):
    try:
        if not is_unit_test(c.path, c.files):
            return [('PASS', 'GEN-TEST-09 not a unit test map')]
        return check_files(c.files)
    except Exception as e:
        return [('FAIL', 'GEN-TEST-09 cannot check unit test display: %s. Fix: repair the unreadable map or script' % e)]


def require_display(test, mod=None):
    """Call before delivering a unit test map; stops the build when its on-screen output is unreadable."""
    rows = rows_for(test, mod)
    for st, msg in rows:
        print('%s %s' % (st, msg))
    if any(st == 'FAIL' for st, _ in rows):
        raise SystemExit(1)
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0], epilog=__doc__.split('\n', 1)[1],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('test', help='unit test map, component folder or dedicated Galaxy script')
    ap.add_argument('--mod', help='embedded mod; code identical to the mod is not treated as test harness code')
    args = ap.parse_args(argv)
    try:
        files = UTC.load(args.test)
        mod = UTC.load(args.mod) if args.mod else None
        if not script_texts(files) and 'Triggers' not in files:
            raise UTC.InputError('no Galaxy script found in the unit test')
        rows = check_files(files, mod=mod)
    except UTC.InputError as e:
        print('FAIL GEN-TEST-09 %s' % e, file=sys.stderr)
        return 2
    except Exception as e:
        print('FAIL GEN-TEST-09 cannot check unit test display: %s' % e, file=sys.stderr)
        return 1
    for st, msg in rows:
        print('%s %s' % (st, msg))
    return 1 if any(st == 'FAIL' for st, _ in rows) else 0


if __name__ == '__main__':
    sys.exit(main())
