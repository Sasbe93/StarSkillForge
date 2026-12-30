"""GEN-MOD-16: Galaxy AbilityCommand indices match the ability's command list and the order's target."""
import os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path[:0] = [p for p in (HERE, TOOLS, os.path.join(TOOLS, 'lib')) if p not in sys.path]
import checks_ability_requirements as A

RULE = 'GEN-MOD-16'
TOKEN = re.compile('"(?:\\\\.|[^"\\\\\\n])*"|//[^\\n]*|/\\*.*?\\*/', re.S)


def clean(text, comments=True):
    def sub(m):
        s = m.group(0)
        if s.startswith('"'):
            return s if comments else '"' + ' ' * (len(s) - 2) + '"'
        return ''.join(c if c == chr(10) else ' ' for c in s)
    return TOKEN.sub(sub, text)


def closing(text, start):
    """Return the index after the parenthesis matching the one at start."""
    depth = 0
    i = start
    quoted = False
    while i < len(text):
        c = text[i]
        if quoted:
            if c == chr(92):
                i += 1
            elif c == '"':
                quoted = False
        elif c == '"':
            quoted = True
        elif c == '(':
            depth += 1
        elif c == ')':
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return len(text)


def split_args(s):
    out, depth, cur, quoted = [], 0, [], False
    i = 0
    while i < len(s):
        c = s[i]
        if quoted:
            cur.append(c)
            if c == chr(92) and i + 1 < len(s):
                i += 1
                cur.append(s[i])
            elif c == '"':
                quoted = False
        else:
            if c == '"':
                quoted = True
                cur.append(c)
            elif c == ',' and depth == 0:
                out.append(''.join(cur).strip())
                cur = []
            else:
                if c in '([':
                    depth += 1
                elif c in ')]':
                    depth -= 1
                cur.append(c)
        i += 1
    out.append(''.join(cur).strip())
    return out


def functions(code):
    masked = clean(code, comments=False)
    out = []
    depth = 0
    start = 0
    head = 0
    for i, c in enumerate(masked):
        if c == '{':
            if depth == 0:
                start = i
            depth += 1
        elif c == '}':
            depth = max(0, depth - 1)
            if depth == 0:
                header = masked[head:start]
                names = re.findall(r'([A-Za-z_]\w*)\s*\(', header)
                out.append((start, i + 1, names[-1] if names else ''))
                head = i + 1
        elif c == ';' and depth == 0:
            head = i + 1
    return out


def assignments(code):
    """Possible constant values assigned to each simple variable."""
    vals = {}
    pattern = re.compile(r'(?<![\w.])(?:(?:const\s+)?(?:string|int)\s+)?([A-Za-z_]\w*)\s*=(?!=)\s*("[^";]*"|-?\d+|[A-Za-z_]\w*)\s*;')
    for m in pattern.finditer(code):
        vals.setdefault(m.group(1), []).append(m.group(2))
    return vals


def resolve(expr, scopes, depth=0):
    expr = expr.strip()
    if depth > 4:
        return []
    if re.fullmatch(r'"[^"]*"', expr):
        return [('str', expr[1:-1])]
    if re.fullmatch(r'-?\d+', expr):
        return [('int', int(expr))]
    if re.fullmatch(r'c_abil\w+Cmd\w+', expr):
        return [('const', expr)]
    for scope in scopes:
        if expr in scope:
            out = []
            for v in scope[expr]:
                if v != expr:
                    for x in resolve(v, scopes, depth + 1):
                        if x not in out:
                            out.append(x)
            return out
    return []


def words(s):
    s = re.sub(r'([a-z0-9])([A-Z])', r'\1 \2', s)
    return re.sub(r'[_\W]+', ' ', s).lower()


POINT_UNLOAD = re.compile(r'\bunload(?:s|ed|ing)?\b.{0,40}\b(?:at|to|on)\s+(?:a\s+|the\s+|target\s+|selected\s+|chosen\s+|given\s+|clicked\s+)*(?:point|position|location|destination|mine|mines)\b|\bunload\s+at\b', re.I)


def judge(files):
    base, cat, where, errors = A.load(files)
    rows = [('FAIL', m.replace(A.RULE, RULE, 1)) for _, m in errors]
    commands = A.data()['commands']
    by_lower = {k.lower(): k for k in cat['abil']}
    constants = {}
    for cls, cmds in commands.items():
        for idx, name in cmds.items():
            constants['c_abil' + cls[len('CAbil'):] + 'Cmd' + name] = (cls, int(idx))
    count = 0
    for raw_name in sorted(files):
        name = raw_name.replace(chr(92), '/')
        if not name.lower().endswith('.galaxy'):
            continue
        src = files[raw_name]
        if isinstance(src, bytes):
            src = src.decode('utf-8-sig', 'replace')
        code = clean(src)
        masked = clean(src, comments=False)
        funcs = functions(src)
        # Global assignments only: remove function bodies.
        global_parts = list(code)
        for a, b, _ in funcs:
            for i in range(a, b):
                if global_parts[i] != chr(10):
                    global_parts[i] = ' '
        global_vals = assignments(''.join(global_parts))
        local_cache = {}

        for m in re.finditer(r'\bAbilityCommand\s*\(', masked):
            begin = m.end() - 1
            end = closing(code, begin)
            args = split_args(code[begin + 1:end - 1])
            if len(args) != 2:
                continue
            fn = next((f for f in funcs if f[0] <= m.start() < f[1]), None)
            scopes = []
            fname = ''
            if fn:
                if fn not in local_cache:
                    local_cache[fn] = assignments(code[fn[0]:fn[1]])
                scopes.append(local_cache[fn])
                fname = fn[2]
            scopes.append(global_vals)

            before = masked[:m.start()]
            wrapper = ''
            w = re.search(r'\b(OrderTargetingPoint|OrderTargetingUnit|Order)\s*\(\s*$', before)
            if w:
                wrapper = w.group(1)
            # A command stored in an abilcmd variable and then used by one kind of order.
            stored = re.search(r'(?:\babilcmd\s+)?\b([A-Za-z_]\w*)\s*=\s*$', before)
            if not wrapper and stored and fn:
                var = stored.group(1)
                uses = set(re.findall(r'\b(OrderTargetingPoint|OrderTargetingUnit|Order)\s*\(\s*' + re.escape(var) + r'\s*[,)]', masked[fn[0]:fn[1]]))
                if len(uses) == 1:
                    wrapper = next(iter(uses))

            line = code.count(chr(10), 0, m.start()) + 1
            lines = src.splitlines()
            context = []
            if 0 < line <= len(lines):
                context.extend(c.group(0) for c in TOKEN.finditer(lines[line - 1]) if not c.group(0).startswith('"'))
                j = line - 2
                while j >= 0 and lines[j].strip().startswith('//'):
                    context.append(lines[j].strip())
                    j -= 1
            if fn:
                # Find the function header start.
                start_line = code.count(chr(10), 0, fn[0])
                while start_line > 0 and fname and fname not in lines[start_line]:
                    start_line -= 1
                    if code.count(chr(10), 0, fn[0]) - start_line > 5:
                        break
                j = start_line - 1
                while j >= 0 and lines[j].strip().startswith('//'):
                    context.append(lines[j].strip())
                    j -= 1
            comment = ' '.join(context)
            fwords = words(fname)
            point_intent = bool(POINT_UNLOAD.search(comment) or POINT_UNLOAD.search(fwords) or re.search(r'\bunloadat\b', fname, re.I))
            unload_context = point_intent or bool(re.search(r'\bunload', fwords)) or bool(re.search(r'\bunload(?:s|ed|ing)?\b', comment, re.I))

            for ak, aid in resolve(args[0], scopes):
                if ak != 'str':
                    continue
                key = aid if aid in cat['abil'] else by_lower.get(aid.lower())
                if not key:
                    continue
                cls = cat['abil'][key].get('tag')
                cmds = commands.get(cls)
                if not cmds:
                    continue
                for ik, idx in resolve(args[1], scopes):
                    if ik == 'const':
                        if idx not in constants:
                            continue
                        ccls, value = constants[idx]
                        if ccls != cls:
                            rows.append(('FAIL', '%s %s:%d: AbilityCommand("%s", %s) uses a command constant of %s, but %s is %s; use a constant of %s'
                                         % (RULE, name, line, key, idx, ccls, key, cls, cls)))
                            continue
                        idx = value
                    elif ik != 'int':
                        continue
                    count += 1
                    loc = '%s %s:%d: AbilityCommand("%s", %d)' % (RULE, name, line, key, idx)
                    cmd = cmds.get(str(idx))
                    if cmd is None:
                        rows.append(('FAIL', '%s has no command with this index in %s; valid commands are %s'
                                     % (RULE + ' ' + loc[len(RULE) + 1:], cls, ', '.join('%s=%s' % (i, n) for i, n in sorted(cmds.items(), key=lambda x: int(x[0]))))))
                        continue
                    if cls != 'CAbilTransport':
                        continue
                    problem = ''
                    level = 'FAIL'
                    if wrapper == 'OrderTargetingPoint' and cmd != 'UnloadAt':
                        problem = '%s is issued as a point order; to unload at a point use UnloadAt (2) with OrderTargetingPoint' % cmd
                    elif wrapper == 'OrderTargetingUnit' and cmd in ('UnloadAt', 'UnloadAll'):
                        problem = '%s does not target a unit; use UnloadAt (2) with OrderTargetingPoint, or UnloadAll (1) with Order' % cmd
                    elif point_intent and cmd != 'UnloadAt':
                        problem = '%s was used where the function name or comment says unload at a point; use UnloadAt (2) with OrderTargetingPoint' % cmd
                    elif unload_context and cmd in ('Load', 'LoadAll'):
                        problem = '%s loads units, but this code unloads; to unload at a point use UnloadAt (2) with OrderTargetingPoint' % cmd
                    elif unload_context and cmd == 'UnloadUnit' and fn and 'UnitCargoGroup' in code[fn[0]:fn[1]] and re.search(r'\bfor\b', code[fn[0]:fn[1]]):
                        level = 'WARN'
                        problem = ('UnloadUnit (3) is issued while iterating the cargo; it unloads one selected passenger. '
                                   'If the transport should unload at a point, use UnloadAt (2) with OrderTargetingPoint; keep UnloadUnit only for deliberate single-passenger unloading')
                    elif wrapper == 'Order' and cmd == 'UnloadAt':
                        problem = 'UnloadAt (2) needs a destination point; use OrderTargetingPoint'
                    if problem:
                        rows.append((level, '%s: %s' % (loc, problem)))
    if not any(s in ('FAIL', 'WARN') for s, _ in rows):
        rows.append(('PASS', '%s %d resolved ability commands match their command lists' % (RULE, count)))
    return list(dict.fromkeys(rows))


def check_files(files):
    try:
        return judge(files)
    except Exception as ex:
        return [('FAIL', '%s ability commands could not be checked: %s: %s; fix the scripts or ability data and rerun' % (RULE, type(ex).__name__, ex))]


def check_map(c):
    return check_files(c.files)


if __name__ == '__main__':
    import checks_upgrade_icons as U
    if len(sys.argv) != 2:
        print('usage: python3 tools/checks/checks_ability_commands.py <map | mod | folder>')
        sys.exit(2)
    result = check_files(U.load_path(sys.argv[1]))
    for status, message in result:
        print('%-4s %s' % (status, message))
    sys.exit(1 if any(s == 'FAIL' for s, _ in result) else 0)
