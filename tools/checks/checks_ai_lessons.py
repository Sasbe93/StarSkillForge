"""Additional custom AI quality checks: terminal attack states, unused caster abilities, periodic
whole-map scans, decision reason codes and capped event logs.

Only recognized patterns are judged; a pass is not proof of in-game behaviour.

  python3 tools/checks/checks_ai_lessons.py script.galaxy [more.galaxy]
"""
import json, os, re, sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path: sys.path.insert(0, HERE)
import checks_ai as AI  # noqa: E402

DATA = os.path.join(HERE, '..', 'lib', 'sc2forge', 'data')


def notes_of(c):
    """Design note texts near the map (Design_Brief.md, Design_Note.md) and inside the archive."""
    texts = []
    d = getattr(c, 'dir', None)
    if d:
        for dd in (d, os.path.dirname(d)):
            for n in ('Design_Brief.md', 'Design_Note.md'):
                p = os.path.join(dd, n)
                if os.path.isfile(p):
                    texts.append(open(p, encoding='utf-8', errors='replace').read())
    for n, b in (getattr(c, 'files', {}) or {}).items():
        if n.replace('/', '\\').split('\\')[-1] in ('Design_Brief.md', 'Design_Note.md'):
            texts.append(b.decode('utf-8', 'replace') if isinstance(b, bytes) else b)
    return '\n'.join(texts)


def overrides(notes, key):
    """{subject: reason} from lines  KEY: <subject> :: <reason>."""
    out = {}
    for m in re.finditer(r'^\s*(?:[-*]\s*)?' + re.escape(key) + r':\s*(\S+)\s*::\s*(\S.*?)\s*$', notes or '', re.M):
        out[m.group(1)] = m.group(2)
    return out


def overridden(ov, *names):
    if '*' in ov or 'all' in ov: return ov.get('*') or ov.get('all')
    for n in names:
        if n in ov: return ov[n]
    return None


# ------------------------------------------------------------------ GEN-AI-20 terminal attack state
ATTACK_ORDER = re.compile(r'AbilityCommand\s*\(\s*"(?:attack|attackwarp|scanmove)', re.I)
WAVE_WORD = re.compile(r'wave|attack|assault|offensive|push', re.I)
DONE_WORD = re.compile(r'done|launched|sent|finished|complete|attacked|once|first|started|over|ended', re.I)


def _attack_functions(sc):
    """Functions that issue attack orders, directly or through one called helper."""
    direct = {f['name'] for f in sc.funcs if ATTACK_ORDER.search(f['body'])}
    out = set(direct)
    for f in sc.funcs:
        called = set(re.findall(r'\b(\w+)\s*\(', f['body']))
        if called & direct: out.add(f['name'])
    return out


def terminal_findings(src):
    sc = AI.Script(src); out = []
    attackers = _attack_functions(sc)
    if not attackers: return out
    flags = {}
    for m in re.finditer(r'\b(?:bool|int)\s+(\w+)\s*(?:\[[^\]]*\]\s*)*=\s*(?:false|0|true|1)\s*;', sc.m):
        n = m.group(1)
        if WAVE_WORD.search(n) and DONE_WORD.search(n): flags[n] = m.start()
    for n in flags:
        sets_done = re.search(r'\b' + re.escape(n) + r'\s*(?:\[[^\]]*\]\s*)?=\s*(?:true|1)\s*;', sc.m)
        resets = re.search(r'(?<!bool )(?<!int )\b' + re.escape(n) + r'\s*(?:\[[^\]]*\]\s*)?=\s*(?:false|0)\s*;', sc.m)
        if not sets_done or resets: continue
        # the flag must be set where an attack is issued (same function or an attack function)
        owner = sc.owner(sets_done.start())
        if not owner or owner['name'] not in attackers: continue
        for c in sc.conditions():
            cond = c['cond']
            blocks = re.search(r'!\s*' + re.escape(n) + r'\b', cond) or \
                re.search(r'\b' + re.escape(n) + r'\s*(?:==\s*(?:false|0)|!=\s*(?:true|1))', cond)
            positive = re.search(r'(?<![!\w])' + re.escape(n) + r'\b(?!\s*(?:==\s*(?:false|0)|!=))', cond) and \
                not re.search(r'!\s*' + re.escape(n) + r'\b', cond)
            guarded = False
            if blocks and c['func']['name'] in attackers:
                guarded = bool(ATTACK_ORDER.search(c['body']) or set(re.findall(r'\b(\w+)\s*\(', c['body'])) & attackers)
            if positive and c['func']['name'] in attackers and AI.stops(c['body']):
                guarded = True
            if guarded:
                out.append(('FAIL', 'script line %d: %s lets the attack logic run only while %s is unset, and %s is never reset; '
                            'the attack logic reaches a terminal state after the first wave. Keep a wave cycle that returns to regrouping '
                            'and launches later waves' % (sc.line(c['pos']), c['func']['name'], n, n)))
                break
    return out


# ------------------------------------------------------------------ GEN-AI-22 periodic whole-map scans
PERIOD_LIMIT = 5.0


def _num(sc, x):
    x = x.strip()
    v = sc.val(x)
    if v is not None: return float(v)
    try: return float(x)
    except ValueError: return None


def _calls(sc):
    """caller -> set(callees)"""
    names = {f['name'] for f in sc.funcs}
    g = {}
    for f in sc.funcs:
        g.setdefault(f['name'], set()).update(n for n in re.findall(r'\b(\w+)\s*\(', f['body']) if n in names and n != f['name'])
    return g


def _reach(g, start):
    seen = set(); stack = [start]
    while stack:
        x = stack.pop()
        if x in seen: continue
        seen.add(x); stack.extend(g.get(x, ()))
    return seen


def periodic_findings(src):
    sc = AI.Script(src); out = []
    byname = {f['name']: f for f in sc.funcs}
    g = _calls(sc)
    periodic = []   # (handler, interval, line)
    creates = []
    for m in re.finditer(r'\bTriggerCreate\s*\(\s*"(\w+)"\s*\)', sc.s):
        var = re.search(r'(\w+(?:\[[^\]\n]*\])?)\s*=\s*$', sc.m[max(0, m.start() - 100):m.start()])
        if var: creates.append((m.start(), var.group(1), m.group(1)))

    def handler_of(tv, pos):
        prev = [h for at, v, h in creates if v == tv and at < pos]
        if prev: return prev[-1]
        later = [h for at, v, h in creates if v == tv]
        return later[0] if later else None

    def number(x):
        v = _num(sc, x)
        if v is not None: return v
        # fixed constants are also used for periodic intervals
        for _ in range(8):
            m = re.search(r'\bconst\s+(?:fixed|int)\s+' + re.escape(x.strip()) + r'\s*=\s*([\w.]+)\s*;', sc.m)
            if not m: return None
            x = m.group(1)
            v = _num(sc, x)
            if v is not None: return v
        return None

    for e in re.finditer(r'\b(?:TriggerAddEventTimePeriodic|TriggerRegisterTimerEventPeriodic)\s*\(', sc.m):
        a = e.end() - 1; b = AI.match_close(sc.m, a)
        if b < 0: continue
        p = AI.args(sc.s[a + 1:b])
        if len(p) < 2: continue
        direct = re.fullmatch(r'TriggerCreate\s*\(\s*"(\w+)"\s*\)', p[0])
        h = direct.group(1) if direct else handler_of(p[0], e.start())
        iv = number(p[1])
        if h and iv is not None: periodic.append((h, iv, sc.line(e.start())))
    # repeating timers whose expire event runs a handler
    for m in re.finditer(r'\bTimerStart\s*\(\s*([^,]+),\s*([^,]+),\s*true\s*,', sc.m):
        iv = number(m.group(2))
        tmr = m.group(1).strip()
        if iv is None: continue
        for e in re.finditer(r'\b(?:TriggerAddEventTimer|TriggerRegisterTimerEvent)\s*\(\s*(\w+(?:\[[^\]\n]*\])?)\s*,\s*' + re.escape(tmr) + r'\s*\)', sc.m):
            h = handler_of(e.group(1), e.start())
            if h: periodic.append((h, iv, sc.line(m.start())))
    seen = set()
    for handler, iv, line in periodic:
        if iv >= PERIOD_LIMIT or handler not in byname or (handler, iv) in seen: continue
        seen.add((handler, iv))
        reach = _reach(g, handler)
        scans = []; banks = []
        for name in sorted(reach):
            f = byname[name]
            for u in re.finditer(r'\bUnitGroup\s*\(', f['body']):
                a = u.end() - 1; b = AI.match_close(f['body'], a)
                if b < 0: continue
                p = AI.args(f['body'][a + 1:b])
                if len(p) >= 3 and p[2].startswith('RegionEntireMap') and (len(p) < 5 or p[4].strip() in ('0', '')):
                    # A count-only victory or objective check does not iterate over every unit in the script.
                    if re.search(r'\bUnitGroupCount\s*\(\s*$', f['body'][max(0, u.start() - 40):u.start()]): continue
                    scans.append(name)
            if re.search(r'\bBankSave\s*\(', f['body']): banks.append(name)
        if scans:
            why = _script_override(src, 'AI_PERIODIC_OK', handler)
            if why:
                out.append(('PASS', 'script line %d: periodic handler %s accepted by AI_PERIODIC_OK :: %s' % (line, handler, why)))
            else:
                out.append(('FAIL', 'script line %d: periodic handler %s runs every %g s and reaches an unbounded whole-map unit-group scan in %s; '
                            'cache or bound map-wide scans, lengthen the interval, or scan only local regions'
                            % (line, handler, iv, ', '.join(sorted(set(scans))))))
        ai_reach = any(is_ai_name(n) for n in reach)
        if banks and (scans or ai_reach):
            out.append(('WARN', 'script line %d: periodic handler %s saves a bank (%s) in the same periodic step as AI or scanning work; '
                        'write banks apart from the heavy AI step' % (line, handler, ', '.join(sorted(set(banks))))))
    return out


def is_ai_name(n):
    return bool(re.search(r'(?:^|_)(?:ai|AI|Ai)(?:_|[A-Z]|$)|AI[A-Z]|Wave', n))


def _script_override(src, key, name):
    # In-script comment: // AI_PERIODIC_OK: <handler> :: <reason>
    text = re.sub(r'(?m)^\s*//\s*', '', src)
    return overrides(text, key).get(name)


# ------------------------------------------------------------------ GEN-AI-23 decision reason codes and event logs
REASON = re.compile(r'"[^"]*(?:WAVE_|DEFEN[CS]E_|HOLD_|RETARGET|FINISH_|REASON|_REASON)[^"]*"|\b\w*reason\w*\b', re.I)
WAVE_FUNC = re.compile(r'wave|attack|assault', re.I)


def decision_findings(src):
    sc = AI.Script(src); out = []
    ai_waves = [f for f in sc.funcs if WAVE_FUNC.search(f['name']) and ATTACK_ORDER.search(f['body'])
                and re.search(r'\b(?:UnitGroup\s*\(|UnitGroupIssueOrder|AI)', f['body'])]
    logs = re.search(r'\bBank(?:ValueSet\w*|Save)\s*\(', sc.m)
    if ai_waves and logs and not REASON.search(sc.s):
        out.append(('WARN', 'script line %d: %s launches AI attacks and the script writes a bank, but no decision reason code '
                    '(for example WAVE_LAUNCH, WAVE_HOLD_<reason>, DEFENSE_<trigger>, RETARGET) is logged'
                    % (sc.line(ai_waves[0]['start']), ai_waves[0]['name'])))
    # Event logs that keep only the last N events: a ring index on an event variable.
    event_name = re.compile(r'event|evt', re.I)
    for m in re.finditer(r'\b(\w+)\s*=\s*(?:\(\s*(\w+)\s*\+\s*1\s*\)\s*%\s*(\w+)|(\w+)\s*\+\s*1\s*%\s*(\w+)|ModI\s*\(\s*(\w+)\s*\+\s*1\s*,\s*(\w+)\s*\))\s*;', sc.m):
        n = m.group(1)
        srcname = m.group(2) or m.group(4) or m.group(6)
        limit = m.group(3) or m.group(5) or m.group(7)
        f = sc.owner(m.start())
        if srcname == n and f and (event_name.search(n) or event_name.search(f['name'])):
            if logging_event(sc, f):
                out.append(event_fail(sc, m.start(), f, limit))
    for c in sc.conditions():
        m = re.fullmatch(r'\s*(\w+)\s*(>=|>)\s*(\w+)\s*', AI.unwrap(c['cond']))
        if not m: continue
        n, _, limit = m.groups(); f = c['func']
        reset = re.fullmatch(r'\s*' + re.escape(n) + r'\s*=\s*0\s*;\s*', c['body'])
        stop = AI.stops(c['body'])
        if (reset or stop) and (event_name.search(n) or event_name.search(f['name'])) and logging_event(sc, f):
            out.append(event_fail(sc, c['pos'], f, limit))
    return out


def event_fail(sc, pos, f, limit):
    return ('FAIL', 'script line %d: %s stores events with a limit of %s and discards events; keep important events for the whole game '
            '(append decision events, or compact old events while preserving wave and decision events)'
            % (sc.line(pos), f['name'], limit))


def logging_event(sc, f):
    if not (re.search(r'event|evt', f['name'], re.I) or re.search(r'log|^lg_|_lg_|logger|record', f['name'], re.I)):
        return False
    return bool(re.search(r'\bBank(?:ValueSet\w*|Save)\s*\(', sc.m)) and bool(
        re.search(r'\bBank(?:ValueSet\w*|Save)\s*\(', f['body']) or re.search(r'log|^lg_|_lg_|logger|record', f['name'], re.I))


# ------------------------------------------------------------------ GEN-AI-21 caster abilities of AI-trained units
BASIC = {'move', 'stop', 'attack', 'patrol', 'holdposition', 'scanmove', 'rally', 'progressrally', 'attackbuilding'}
def _xml_entries(data):
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        return []
    return list(root)


def _catalogs(files):
    units = {}; abils = {}
    for n, b in files.items():
        nn = n.replace('/', '\\').lower()
        if nn.endswith('unitdata.xml'):
            for e in _xml_entries(b):
                if e.get('id'): units.setdefault(e.get('id'), []).append(e)
        elif nn.endswith('abildata.xml'):
            for e in _xml_entries(b):
                if e.get('id'): abils.setdefault(e.get('id'), []).append(e)
    return units, abils


def _json(path):
    with open(path, encoding='utf-8') as fh: return json.load(fh)


_STOCK_CACHE = {}


def _stock():
    if not _STOCK_CACHE:
        _STOCK_CACHE['abilities'] = _json(os.path.join(HERE, 'data', 'stock_ai_abilities.json'))['active']
        _STOCK_CACHE['units'] = _json(os.path.join(DATA, 'abil_arrays.json'))['units']
    return _STOCK_CACHE


# Cosmetic emotes and engine-internal abilities are not caster abilities.
NON_CASTER = re.compile(r'^(?:Spray.*|.*WeaponCooldown|WorkerStopIdleAbility.*|WorkerChannelStopIdle)$')
ACTIVE_CLASSES = ('CAbilEffectInstant', 'CAbilEffectTarget')


def _ability(abils, aid):
    """(is active castable ability, autocast enabled by default). Resolve local and stock parents."""
    stock = _stock()['abilities']
    cur = aid; seen = set(); cls = None; auto = None
    while cur and cur not in seen:
        seen.add(cur)
        entries = abils.get(cur, [])
        parent = None
        for e in entries:
            if e.tag != 'CAbil': cls = cls or e.tag
            if e.get('parent'): parent = e.get('parent')
            for fl in e.findall('Flags'):
                if fl.get('index') == 'AutoCast' and auto is None:
                    auto = fl.get('value') in ('1', 'true')
        if cur in stock:
            if cls is None: cls = 'CAbilEffectTarget'
            if auto is None: auto = stock[cur]
            break
        cur = parent
    # AutoCast allows autocast, but the ability starts disabled when AutoCastOn is explicitly 0.
    enabled_start = None
    cur = aid; seen = set()
    while cur and cur not in seen and cur in abils:
        seen.add(cur); parent = None
        for e in abils[cur]:
            if e.get('parent'): parent = e.get('parent')
            for fl in e.findall('Flags'):
                if fl.get('index') == 'AutoCastOn' and enabled_start is None:
                    enabled_start = fl.get('value') in ('1', 'true')
        cur = parent
    if auto and enabled_start is False:
        auto = 'optional'
    if cls is None:
        return False, False
    return cls in ACTIVE_CLASSES, auto


def _unit_links(units, uid, seen=None):
    seen = set() if seen is None else seen
    if not uid or uid in seen: return []
    seen.add(uid)
    stock = _stock()['units']
    entries = units.get(uid, [])
    if not entries:
        return list(stock.get(uid, []))
    parent = next((e.get('parent') for e in entries if e.get('parent')), None)
    if uid in stock:
        links = list(stock[uid])
    else:
        links = list(_unit_links(units, parent, seen)) if parent else []
    for e in entries:
        for a in e.findall('AbilArray'):
            idx = a.get('index')
            if idx is not None and idx.isdigit():
                i = int(idx)
                while len(links) <= i: links.append('')
                if a.get('removed') == '1': links[i] = ''
                elif a.get('Link'): links[i] = a.get('Link')
            elif a.get('removed') == '1':
                if a.get('Link') in links: links.remove(a.get('Link'))
            elif a.get('Link'):
                links.append(a.get('Link'))
    return links


def caster_findings(files, scripts, manifest):
    units, abils = _catalogs(files)
    if not units: return []
    script = '\n'.join(scripts)
    sc = AI.Script(script)
    out = []
    players = manifest.get('players') or []
    scripted = [p for p in players if p.get('control') == 'computer' and p.get('ai') not in (None, '', 'melee')]
    if not scripted and players and not any(p.get('control') == 'computer' for p in players):
        return []
    ai_code = any(is_ai_name(f['name']) for f in sc.funcs) and ATTACK_ORDER.search(sc.s)
    if not (scripted or ai_code): return []
    strings = set(re.findall(r'"((?:\\.|[^"\\\n])*)"', sc.s))
    used = set(strings)
    for s in strings:
        if ',' in s: used.add(s.split(',')[0].strip())
    enabled = set(re.findall(r'\bUnitAbilityAutoCast\w*\s*\([^;]*?"(\w+)"', sc.s))
    stock_units = _stock()['units']
    if 'facts' not in _STOCK_CACHE:
        _STOCK_CACHE['facts'] = _json(os.path.join(DATA, 'unit_facts.json'))['units']
    facts = _STOCK_CACHE['facts']
    for uid, entries in sorted(units.items()):
        if not any(e.tag == 'CUnit' for e in entries): continue
        if uid not in strings: continue
        if uid in stock_units: continue   # an override of a stock unit; judge custom units
        chain = [x for x in _unit_links(units, uid) if x]
        # Structures train and build; judge mobile units.
        cur = uid; structure = False; hops = 0
        for e in entries:
            for fl in e.findall('Attributes'):
                if fl.get('index') == 'Structure':
                    structure = fl.get('value') == '1'; hops = 99
            if hops == 99: break
        while hops < 10 and cur and cur in units:
            nxt = next((e.get('parent') for e in units[cur] if e.get('parent')), None)
            if cur in facts:
                break
            cur = nxt; hops += 1
        if hops < 99 and cur and (facts.get(cur) or {}).get('structure'): structure = True
        if structure: continue
        for aid in dict.fromkeys(chain):
            active, auto = _ability(abils, aid)
            if not active or auto is True: continue
            if aid in enabled: continue
            if aid in used: continue
            if aid in BASIC or NON_CASTER.match(aid): continue
            out.append(('FAIL', 'custom unit %s has ability %s, which is not autocast and is never issued by the script; '
                        'an AI that trains this unit never uses it. Add autocast or a cast routine, or document why the ability is player-only'
                        % (uid, aid)))
    return out


# ------------------------------------------------------------------ GEN-AI-01/04 and GEN-AI-13/14 economy and detection
GAS_BUILD = re.compile(r'AbilityCommand\s*\(\s*"(?:ZergBuild|TerranBuild|ProtossBuild)"\s*,\s*\d+\s*\)')
GAS_TARGET = re.compile(r'geyser|gas|vespene|extractor|refinery|assimilator', re.I)
def economy_findings(src):
    """Recognized custom AI economy functions. Returns [(rule, status, message)]."""
    sc = AI.Script(src); out = []
    for f in sc.funcs:
        n = f['name']; b = f['body']
        if not re.search(r'econom|mine|mining|gas|worker|harvest|resource', n, re.I): continue
        if not is_ai_name(n) and not any(is_ai_name(x['name']) for x in sc.funcs): continue
        gas_build = None
        for m in GAS_BUILD.finditer(b):
            line_start = b.rfind(';', 0, m.start()) + 1
            line_end = b.find(';', m.end())
            stmt = b[line_start:line_end if line_end >= 0 else len(b)]
            if GAS_TARGET.search(stmt) or GAS_TARGET.search(b[max(0, m.start() - 700):m.start()]):
                gas_build = m; break
        if not gas_build:
            gas_build = re.search(r'UnitCreate\s*\(\s*[^,]+,\s*"(?:Extractor|Refinery|Assimilator)"', b)
        if gas_build:
            # Only conditions guarding the gas order count: enclosing branches and earlier early-return guards.
            worker_gate = False
            at = f['body_start'] + 1 + gas_build.start()
            worker_term = re.compile(r'worker|\bminers?\b|\w*_miners?\b|mining|mineralworkers?|mineral_workers?|drones?\b|saturat|'
                                     r'"(?:Drone|SCV|Probe)"|\bws\b', re.I)
            candidates = [c['cond'] for c in sc.conditions() if c['func'] is f and
                          ((c['start'] <= at < c['end']) or (c['pos'] < at and AI.stops(c['body'])))]
            for cond in candidates:
                for term in re.split(r'&&|\|\|', cond):
                    if not re.search(r'<|<=|>|>=', term): continue
                    if worker_term.search(term): worker_gate = True
                    for v in set(re.findall(r'\b[A-Za-z_]\w*\b', term)):
                        if v in f['args'].split() or re.search(r'\bint\s+' + re.escape(v) + r'\b', f['args']): continue
                        for assign in re.finditer(r'\b' + re.escape(v) + r'\s*=(?!=)\s*([^;]+);', b):
                            value = assign.group(1).replace('PlayerGetPropertyInt(p, c_playerPropMinerals)', '')
                            if 'PlayerGetPropertyInt' in value or 'MineralField' in value: continue
                            if worker_term.search(value): worker_gate = True
                            for w in re.findall(r'UnitGroupCount\s*\(\s*(\w+)', value):
                                for g_as in re.finditer(r'\b' + re.escape(w) + r'\s*=(?!=)\s*([^;]+);', b):
                                    if worker_term.search(g_as.group(1)): worker_gate = True
            if not worker_gate:
                out.append(('GEN-AI-01', 'FAIL', 'script line %d: %s builds gas without a condition on the number of mineral workers; '
                            'build gas only after the mineral-worker threshold (GEN-AI-01)'
                            % (sc.line(f['body_start'] + 1 + gas_build.start()), n)))
        # Reassigning mineral workers to gas needs a ratio, reserve or saturation rule.
        transfer = None
        for br in re.finditer(r'\belse\s*(?:if\s*\([^{;]*\))?\s*\{', sc.m[f['body_start'] + 1:f['end']]):
            st = f['body_start'] + 1 + br.end() - 1
            en = AI.match_close(sc.m, st)
            if en < 0: continue
            branch = sc.s[st:en]
            if re.search(r'Order|Issue|Harvest|Gather', branch) and re.search(r'gas|extract|refiner|assimilat|vespene', branch, re.I):
                head = sc.m[f['body_start'] + 1:f['body_start'] + 1 + br.start()]
                if re.search(r'UnitOrderCount|OrderGetTargetUnit|Mineral', head + branch, re.I):
                    transfer = f['body_start'] + 1 + br.start()
        if transfer is not None:
            ratio = re.search(r'ratio|saturat|reserve|per.?gas|min(?:imum)?mineral|minerals?workers?|mineralworkers?|'
                              r'\b\w*miner\w*\s*(?:<|<=|>|>=)|(?:<|<=|>|>=)\s*\w*miner\w*', b, re.I)
            if not ratio:
                out.append(('GEN-AI-04', 'FAIL', 'script line %d: %s moves busy workers to gas without a mineral worker ratio, reserve or saturation rule; '
                            'keep mineral lines saturated' % (sc.line(transfer), n)))
    return out


DETECTOR = re.compile(r'"(?:Overseer|Observer|Raven|MissileTurret|PhotonCannon|SporeCrawler|SporeCrawlerUprooted|Burrow\w*|OrbitalCommand)"|'
                      r'\b\w*detect\w*\b', re.I)
def detector_findings(src, files):
    """A scripted custom AI economy/army script must produce detection when the map or its opponents have hidden units."""
    sc = AI.Script(src)
    ai = [f for f in sc.funcs if is_ai_name(f['name'])]
    if not ai: return []
    trains = [f for f in ai if re.search(r'train|produc|build|econom|step|army', f['name'], re.I)]
    if not trains: return []
    units, abils = _catalogs(files)
    hidden = False
    for uid, entries in units.items():
        for link in _unit_links(units, uid):
            if link and re.search(r'Burrow\w*Down|^Burrow|Cloak|PermaCloak|^GhostCloak', link) and ('"%s"' % uid) in sc.s:
                hidden = True
    if re.search(r'"(?:DarkTemplar|Banshee|Ghost|Lurker\w*|WidowMine|Ravager\w*|DT\w*)"', sc.s): hidden = True
    if not hidden: return []
    reach = set()
    g = _calls(sc)
    for f in ai: reach |= _reach(g, f['name'])
    byname = {f['name']: f for f in sc.funcs}
    text = '\n'.join(byname[n]['body'] for n in reach if n in byname)
    # Custom detector units declare Detector or Attributes Detector in UnitData.
    custom_det = set()
    for uid, entries in units.items():
        for e in entries:
            for ch in list(e):
                if ch.tag == 'Detector' or (ch.tag in ('Flags', 'Attributes') and ch.get('index') == 'Detector' and ch.get('value') == '1'):
                    custom_det.add(uid)
    if DETECTOR.search(text) or any(('"%s"' % d) in text for d in custom_det): return []
    return [('WARN', 'script line %d: the scripted AI produces or manages an army and hidden enemy units are present, but its reachable code '
             'names no detector; train or build detection against cloaked and burrowed enemies' % sc.line(trains[0]['start']))]


def _register_economy(check):
    @check('ai_economy', ['GEN-AI-01', 'GEN-AI-04', 'GEN-AI-13', 'GEN-AI-14'], 'static')
    def ai_economy(c):
        """Scripted AI delays gas until enough workers mine minerals, keeps mineral workers by a ratio, and has detection."""
        rows = []
        files = {k: (v if isinstance(v, bytes) else str(v).encode()) for k, v in (getattr(c, 'files', {}) or {}).items()}
        for s in AI.context_scripts(c):
            rows += [(st, msg) for _, st, msg in economy_findings(s)]
            rows += detector_findings(s, files)
        return result(rows, 'no early gas, unguarded transfer of mineral workers or missing AI detection found')


def result(rows, ok):
    return AI.result(rows, ok)


def register():
    from checks import check
    _register_economy(check)

    @check('ai_wave_terminal', ['GEN-AI-20'], 'static')
    def ai_wave_terminal(c):
        """Attack logic does not stop permanently after the first wave through a flag that is never reset."""
        rows = []
        for s in AI.context_scripts(c): rows += terminal_findings(s)
        return result(rows, 'no terminal attack state after the first wave found')

    @check('ai_periodic_budget', ['GEN-AI-22'], 'static')
    def ai_periodic_budget(c):
        """Periodic triggers under 5 s do not run unbounded whole-map unit-group scans."""
        rows = []
        for s in AI.context_scripts(c): rows += periodic_findings(s)
        return result(rows, 'no frequent periodic trigger with an unbounded whole-map scan found')

    @check('ai_decision_log', ['GEN-AI-23'], 'static')
    def ai_decision_log(c):
        """AI decision logs carry reason codes, and event logs do not keep only the last N events."""
        rows = []
        for s in AI.context_scripts(c): rows += decision_findings(s)
        return result(rows, 'no missing decision reason codes or last-N event ring found')

    @check('ai_caster_abilities', ['GEN-AI-21'], 'static')
    def ai_caster_abilities(c):
        """Abilities of custom units used by a scripted AI are autocast or issued by the script."""
        files = {k: (v if isinstance(v, bytes) else str(v).encode()) for k, v in (getattr(c, 'files', {}) or {}).items()}
        rows = caster_findings(files, AI.context_scripts(c), getattr(c, 'manifest', {}) or {})
        ov = overrides(notes_of(c), 'AI_CASTER_OK')
        kept = []
        for st, msg in rows:
            m = re.match(r'custom unit (\S+) has ability (\S+),', msg)
            why = overridden(ov, *(m.groups() if m else ()))
            kept.append(('PASS', msg.split(';')[0] + ': accepted by design note AI_CASTER_OK :: ' + why) if why else (st, msg))
        return result(kept, 'no unused caster ability on AI-used custom units found')


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(2)
    failed = False
    for path in sys.argv[1:]:
        source = open(path, encoding='utf-8', errors='replace').read()
        for fn in (terminal_findings, periodic_findings, decision_findings):
            for st, msg in fn(source):
                print('%s %s: %s' % (st, os.path.basename(path), msg)); failed |= st == 'FAIL'
    sys.exit(1 if failed else 0)
else:
    import checks as _checks  # noqa: F401
    if hasattr(_checks, 'check'):
        register()
