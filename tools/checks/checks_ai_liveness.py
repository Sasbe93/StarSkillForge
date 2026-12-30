"""GEN-AI-26: custom AI attack cycles must not stall while gathering or defending."""
import os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path: sys.path.insert(0, HERE)

ATTACK = re.compile(r'AbilityCommand\s*\(\s*"(?:attack|attackwarp|scanmove)', re.I)
STATE = re.compile(r'\b\w*(?:wave|gather|regroup|assault|offensive|retreat)\w*(?:state|status|phase|mode)\w*\b|\b\w*(?:is)?(?:gathering|regrouping|retreating)\w*\b', re.I)
TIME = re.compile(r'GameGetMissionTime|TimerRemaining|TimerElapsed|GameGetRealTime|\b\w*(?:now|time|elapsed)\w*\b', re.I)
TIMEOUT_NAME = re.compile(r'timeout|stall|watchdog|gather|regroup|rallysince|holdsince', re.I)
SUPERIOR = re.compile(r'superior|outnumber|finish_?weak|enemyweak|weaker|advantage|dominant|overwhelm', re.I)
SUPPLY = re.compile(r'c_playerPropSupplies(?:Used|Made|Limit)|\b\w*(?:supply_?cap\w*|max_?supply|supply_?capped|supply_?blocked)\w*\b|\b\w*Free\s*\(', re.I)
RETARGET = re.compile(r'retarget|retarget\w*|\b\w*(?:next|new|alternate|alternative|fallback)_?(?:enemy)?target\w*|\b\w*FindEnemyTarget\b', re.I)
DEAD = re.compile(r'UnitIsAlive|UnitIsDead|==\s*null|!=\s*null|\b\w*(?:target\w*(?:gone|dead|lost|destroyed)|still|valid)\w*\b', re.I)
SCOUT = re.compile(r'scout|sweep|explor|search', re.I)
DEFENSE = re.compile(r'\b\w*(?:defen[cs]e|defend\w*|base_?threat)\w*\b', re.I)
DEFENSE_TIME = re.compile(r'\b\w*(?:defen[cs]e\w*|defend\w*|threat\w*)(?:since|start|time|until|timeout|elapsed|limit)\w*\b|\b\w*(?:since|start|time|until|timeout|elapsed|limit)\w*(?:defen[cs]e|defend|threat)\w*\b', re.I)


def _ai():
    import checks_ai
    return checks_ai


def _closure(sc, f):
    by = {}
    for x in sc.funcs:
        by.setdefault(x['name'], x)
    seen = {f['name']}; todo = [f]; out = [f]
    while todo:
        cur = todo.pop()
        A = _ai()
        masked = A.strip(cur['body'], strings=True)
        for n in re.findall(r'\b(\w+)\s*\(', masked):
            if n in by and n not in seen and len(out) < 40:
                seen.add(n); todo.append(by[n]); out.append(by[n])
    return out


def _is_cycle(sc, f):
    name = f['name']
    if not (re.search(r'ai|wave|assault|offensive|attack', name, re.I) or re.search(r'_ai|AI', name)):
        return False
    if not STATE.search(f['body']):
        return False
    if ATTACK.search(f['body']):
        return True
    return any(ATTACK.search(x['body']) for x in _closure(sc, f)[1:4])


def _launch_conditions(sc, names):
    """Conditions that can launch an attack, expanded with assignments to their variables."""
    text = '\n'.join(f['body'] for f in sc.funcs if f['name'] in names)
    assigns = {}
    for m in re.finditer(r'\b(\w+)\s*(?:\[[^\]]*\])?\s*=(?!=)\s*([^;]+);', text):
        assigns.setdefault(m.group(1), []).append(m.group(2))
    attackers = {f['name'] for f in sc.funcs if f['name'] in names and ATTACK.search(f['body'])}

    conds = []
    for c in sc.conditions():
        if c['func']['name'] not in names:
            continue
        b = c['body']
        flag = re.search(r'\b\w*(?:launch|attack)\w*\s*(?:\[[^\]]*\])?\s*=\s*(?:true|1)\s*;', b, re.I)
        if ATTACK.search(b) or flag or any(re.search(r'\b' + re.escape(n) + r'\s*\(', b) for n in attackers):
            conds.append(c['cond'])

    def expand(cond, depth=3):
        seen = set(); parts = [cond]; frontier = [cond]
        for _ in range(depth):
            nxt = []
            for p in frontier:
                for n in re.findall(r'\b\w+\b', _ai().strip(p, strings=True)):
                    if n in seen: continue
                    seen.add(n)
                    for v in assigns.get(n, []):
                        parts.append(n + ' ' + v); nxt.append(v)
                    parts.append(n)
                for n in re.findall(r'\b(\w+)\s*\(', p):
                    for f in sc.funcs:
                        if f['name'] == n and f['name'] not in attackers and n not in seen and len(f['body']) < 1500:
                            seen.add(n); parts.append(f['body'])
            frontier = nxt
        return '\n'.join(parts)
    return conds, expand


def _local_retreats(sc, funcs):
    """Retreat comparisons that count only own units already near the target."""
    out = []
    for f in funcs:
        local = set()
        for c in sc.conditions():
            if c['func'] is not f: continue
            if 'DistanceBetweenPoints' in c['cond'] or 'RegionContainsPoint' in c['cond']:
                for m in re.finditer(r'\b(\w+)\s*(?:\+=|=\s*\1\s*\+)', c['body']):
                    n = m.group(1)
                    if not re.search(r'enem|^en|foe|threat|hostile|opp', n, re.I):
                        local.add(n)
        for c in sc.conditions():
            if c['func'] is not f: continue
            retreat = re.search(r'\b\w*retreat\w*', c['body'], re.I)
            if not retreat: continue
            for n in sorted(local):
                if re.search(r'\b' + re.escape(n) + r'\b', c['cond']) and re.search(r'[<>]', c['cond']):
                    out.append((c['pos'], f['name'], n))
    return out


def findings(src, notes=''):
    A = _ai()
    import checks_ai_lessons as L
    sc = A.Script(src); out = []
    ov = L.overrides(notes, 'AI_ATTACK_LIVENESS_OK')
    roots = [f for f in sc.funcs if _is_cycle(sc, f)]
    # A caller and its helper form one cycle: report only the innermost cycle functions.
    root_names = {f['name'] for f in roots}
    inner = []
    for f in roots:
        called = set(re.findall(r'\b(\w+)\s*\(', A.strip(f['body'], strings=True)))
        if not ((called & root_names) - {f['name']}):
            inner.append(f)
    for f in inner:
        funcs = _closure(sc, f)
        names = {x['name'] for x in funcs}
        text = '\n'.join(x['body'] for x in funcs)
        conds, expand = _launch_conditions(sc, names)
        expanded = [(c, expand(c)) for c in conds]
        where = 'script line %d: %s' % (sc.line(f['start']), f['name'])
        rows = []

        def fail(msg):
            rows.append(('FAIL', where + ' ' + msg))

        timeout = any(re.search(r'(?:GameGetMissionTime|TimerRemaining|TimerElapsed)\s*\([^)]*\)[^;\n]*[<>]|[<>][^;\n]*(?:GameGetMissionTime|TimerRemaining|TimerElapsed)\s*\(', e)
                      and (TIMEOUT_NAME.search(line)) 
                      for c, e in expanded for line in e.split('\n'))
        if not timeout:
            fail('has no timed exit from gathering: launch the available army after a bounded gathering time (for example 45-90 seconds).')

        if DEFENSE.search(f['body']):
            limited = False
            for c in sc.conditions():
                if c['func']['name'] in names and DEFENSE_TIME.search(c['cond']) and TIME.search(c['cond']):
                    limited = True
            if not limited:
                fail('switches units to defense without a time limit: after a bounded defense time, keep only the units needed against the local threat and send the rest to attack.')

        if not any(SUPERIOR.search(e) for c, e in expanded):
            fail('does not launch when the army is superior to the known enemy: compare the whole friendly army with the seen enemy combat units and attack immediately when stronger.')
        if not any(SUPPLY.search(e) for c, e in expanded):
            fail('does not launch at the supply cap: read the supply used and launch the army when it reaches its maximum supply.')

        retarget = bool(RETARGET.search(text)) and bool(DEAD.search(text)) and bool(SCOUT.search(text))
        if not retarget:
            fail('has no complete retarget path: when the target is destroyed, attack the nearest known or remaining enemy structure, and scout when none is known.')

        for pos, name, var in _local_retreats(sc, funcs):
            rows.append(('FAIL', "script line %d: %s decides to retreat from '%s', which counts only own units near the target; "
                         "compare against the whole attacking army so the arriving vanguard does not send a superior army home." % (sc.line(pos), name, var)))

        bank = any(re.search(r'\bBank(?:ValueSet\w*|Save)\s*\(', x['body']) for x in funcs)
        logs = []
        lognames = {x['name'] for x in funcs if re.search(r'\bBank(?:ValueSet\w*|Save)\s*\(', x['body'])}
        changed = True
        while changed:
            changed = False
            for x in funcs:
                if x['name'] not in lognames and any(re.search(r'\b' + re.escape(n) + r'\s*\(', x['body']) for n in lognames):
                    lognames.add(x['name']); changed = True
        # Collect calls to logging helpers and direct bank writes.
        for x in funcs:
            for m in re.finditer(r'\b(\w+)\s*\(', A.strip(x['body'], strings=True)):
                n = m.group(1)
                if n in lognames or re.fullmatch(r'Bank(?:ValueSet\w*|Save)', n):
                    end = x['body'].find(';', m.start())
                    logs.append(x['body'][m.start():end if end >= 0 else len(x['body'])])
        logtext = '\n'.join(logs)
        # Include values passed through dynamic decision tags and helper-generated fields.
        for m in re.finditer(r'\b\w*(?:reason|launchReason)\w*\s*=\s*"([^"]*)"', text, re.I):
            logtext += '\n' + m.group(1)
        missing = []
        if not bank:
            missing.append('bank log')
        for label, pat in [
            ('launch', r'launch|attack_?start|wave_?start|finish_?weak'),
            ('retreat', r'retreat|withdraw'),
            ('target', r'target|tgt'),
            ('strength ratio', r'ratio|strength|own\w*='),
            ('hold reason', r'hold|wait|why|reason'),
        ]:
            if label == 'retreat' and not re.search(r'\b\w*(?:retreat\w*|withdraw\w*)\s*(?:\(|\[|=)', f['body'], re.I):
                continue
            if not re.search(pat, logtext, re.I):
                missing.append(label)
        if missing:
            fail('does not log attack decisions completely (missing: %s); write launch, retreat, target, strength ratio and the reason for holding to the existing bank log.' % ', '.join(missing))

        why = ov.get(f['name'])
        for st, msg in rows:
            if why:
                out.append(('PASS', msg + ' Accepted by design note AI_ATTACK_LIVENESS_OK :: ' + why))
            else:
                out.append((st, msg))
    return out


def check_map(c):
    A = _ai()
    import checks_ai_lessons as L
    try:
        src = '\n'.join(A.context_scripts(c))
        rows = findings(src, L.notes_of(c))
    except Exception as e:
        return [('FAIL', 'ai_attack_liveness could not analyse the scripts: %s' % e)]
    return A.result(rows, 'no stalled custom AI attack cycle found')


def mod_findings(files, path):
    """Rows for the script files of a mod."""
    try:
        import types
        import checks_ai_lessons as L
        c = types.SimpleNamespace(files=files, script='', manifest={}, dir=path if path and os.path.isdir(path) else None)
        return check_map(c)
    except Exception as e:
        return [('FAIL', 'ai_attack_liveness could not analyse the mod: %s' % e)]


def register():
    from checks import check

    @check('ai_attack_liveness', ['GEN-AI-26'], 'static')
    def ai_attack_liveness(c):
        """Custom AI leaves gathering and defense, attacks when superior or at max supply, retargets and logs decisions."""
        return check_map(c)


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(2)
    failed = False
    for path in sys.argv[1:]:
        try:
            with open(path, encoding='utf-8', errors='replace') as fh:
                rows = findings(fh.read())
        except OSError as e:
            print('cannot read %s: %s' % (path, e)); sys.exit(2)
        for st, msg in rows:
            print('%s %s: %s' % (st, os.path.basename(path), msg)); failed |= st == 'FAIL'
        if not rows:
            print('PASS %s: no stalled custom AI attack cycle found' % os.path.basename(path))
    sys.exit(1 if failed else 0)
else:
    import checks as _checks  # noqa: F401
    if hasattr(_checks, 'check'):
        register()
