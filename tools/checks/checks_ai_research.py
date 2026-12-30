"""Custom AI research: weapon and armor lines, unit upgrades, current-level checks, research buildings and logging.

Only recognized patterns are judged; a pass is not proof of in-game behaviour.

  python3 tools/checks/checks_ai_research.py script.galaxy [GameData directory]
"""
import collections, json, os, re, sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path: sys.path.insert(0, HERE)
import checks_ai as AI  # noqa: E402
from checks_ai_lessons import notes_of, overrides, overridden  # noqa: E402


def parse(b):
 try: return list(ET.fromstring(b))
 except Exception: return []

def catalog():
 return {'research':{},'train':{},'upgrades':{},'units':{}}

def merge(cat, kind, entries):
 for a in entries:
  i=a.get('id')
  if not i: continue
  k=i.lower()
  if kind=='abil':
   typ=a.tag
   parent=(a.get('parent') or '').lower()
   isres=typ=='CAbilResearch' or k in cat['research'] or parent in cat['research']
   istrain=typ in ('CAbilTrain','CAbilWarpTrain','CAbilMorph') or k in cat['train'] or parent in cat['train']
   if not (isres or istrain): continue
   target=cat['research'] if isres else cat['train']
   if k not in target:
    if parent in target:
      target[k]=dict(target[parent]); target[k]=json.loads(json.dumps(target[k]))
    else: target[k]={'id':i,'cmds':{}}
   elif parent in target:
      pass
   napp=0
   for c in a:
    if c.tag!='InfoArray': continue
    idx=c.get('index')
    m=re.search(r'(\d+)$',idx or '')
    if m: cmd=str(int(m.group(1))-1)
    elif idx is None:
      cmd=str(len(target[k]['cmds']))
    else: continue
    if c.get('removed')=='1':
      target[k]['cmds'].pop(cmd,None); continue
    if isres:
      up=c.get('Upgrade')
      if up is not None:
        if up and up!='None': target[k]['cmds'][cmd]=up
        else: target[k]['cmds'].pop(cmd,None)
    else:
      us=[]
      if c.get('Unit'): us.append(c.get('Unit'))
      for x in c:
        if x.tag=='Unit' and x.get('value'):
          if x.get('value') not in us: us.append(x.get('value'))
      if us: target[k]['cmds'][cmd]=us
  elif kind=='upgrade':
   u=cat['upgrades'].setdefault(k,{'id':i,'parent':None,'units':[]})
   if a.get('parent'): u['parent']=a.get('parent').lower()
   for c in a:
    refs=[]
    if c.tag=='AffectedUnitArray' and c.get('value') and c.get('removed')!='1':
      refs=[c.get('value')]
    elif c.tag=='EffectArray' and c.get('Reference'):
      parts=c.get('Reference').split(',')
      if len(parts)>=2 and parts[0]=='Unit': refs=[parts[1]]
    for x in refs:
      if x not in u['units']:u['units'].append(x)
  elif kind=='unit':
   u=cat['units'].setdefault(k,{'id':i,'parent':None,'abils':[]})
   if a.get('parent'):u['parent']=a.get('parent').lower()
   for c in a:
    if c.tag=='AbilArray' and c.get('Link') and c.get('removed')!='1':
      x=c.get('Link').lower()
      if x not in u['abils']:u['abils'].append(x)


LEVEL = re.compile(r'\b(?:TechTreeUpgradeCount|TechTreeUpgradeAddLevel)\s*\(')
AI_NAME = re.compile(r'(?:^|_)(?:ai|AI|Ai|computer|Computer)(?:_|\d|[A-Z]|$)|AI[A-Z]')
LOG = re.compile(r'\b(?:BankValueSet\w*|\w*(?:[Ll]og|[Rr]ecord|[Ee]vent|[Ee]vt)\w*)\s*\(')
WORKERS = {'scv', 'drone', 'probe', 'mule', 'overlord'}
RULE = 'GEN-AI-27'
DATA_FILE = os.path.join(HERE, 'data', 'stock_ai_research.json')


def category(up):
    n = up.lower()
    if re.search(r'armor|armour|carapace|plating|shield', n) and re.search(r'level\d+$', n):
        return 'armor'
    if re.search(r'weapon|attack', n) and re.search(r'level\d+$', n):
        return 'weapon'
    return 'unit'


def literal(x):
    x = x.strip()
    if len(x) >= 2 and x[0] == '"' and x[-1] == '"':
        return x[1:-1]
    return None


def load(files=None):
    with open(DATA_FILE, encoding='utf-8') as fh:
        cat = json.load(fh)
    kinds = {'abildata.xml': 'abil', 'upgradedata.xml': 'upgrade', 'unitdata.xml': 'unit'}
    for n in sorted(files or {}):
        base = n.replace('/', '\\').split('\\')[-1].lower()
        if base in kinds:
            b = files[n]
            merge(cat, kinds[base], parse(b if isinstance(b, (bytes, str)) else str(b)))
    return cat


class Analysis:
    def __init__(self, scripts, files=None):
        self.sc = AI.Script('\n'.join(scripts))
        self.cat = load(files)
        self.fn = {f['name']: f for f in self.sc.funcs}
        self.graph = {}
        names = set(self.fn)
        for f in self.sc.funcs:
            mask = self.sc.m[f['body_start']:f['end'] + 1]
            self.graph[f['name']] = [n for n in dict.fromkeys(re.findall(r'\b(\w+)\s*\(', mask))
                                     if n in names and n != f['name']]
        self.roots = [n for n in self.fn if AI_NAME.search(n)]
        self.ai = self.reach(self.roots)

    def reach(self, start):
        seen = set(); todo = list(start)
        while todo:
            n = todo.pop()
            if n in seen or n not in self.fn: continue
            seen.add(n); todo.extend(self.graph.get(n, []))
        return seen

    def calls_in(self, f, name=None):
        mask = self.sc.m
        pat = re.compile(r'\b' + re.escape(name) + r'\s*\(') if name else re.compile(r'\b(\w+)\s*\(')
        for m in pat.finditer(mask, f['body_start'], f['end'] + 1):
            a = m.end() - 1; b = AI.match_close(mask, a)
            if b >= 0:
                yield dict(name=name or m.group(1), args=AI.args(self.sc.s[a + 1:b]), pos=m.start())

    def params(self, f):
        out = []
        for p in AI.args(f['args']):
            m = re.search(r'(\w+)\s*$', p)
            out.append(m.group(1) if m else '')
        return out

    def resolve(self, f, arg, seen=None):
        """Possible constant values of an argument, following simple aliases and wrapper parameters."""
        seen = set() if seen is None else seen
        x = arg.strip()
        lit = literal(x)
        if lit is not None: return {lit.lower()}
        v = self.sc.val(x)
        if v is not None: return {v}
        if not re.fullmatch(r'\w+', x): return set()
        key = (f['name'], x)
        if key in seen or len(seen) > 8: return set()
        seen.add(key)
        out = set()
        ps = self.params(f)
        if x in ps:
            idx = ps.index(x)
            for cn in self.ai:
                for c in self.calls_in(self.fn[cn], f['name']):
                    if idx < len(c['args']):
                        out |= self.resolve(self.fn[cn], c['args'][idx], set(seen))
        return out

    def commands(self):
        """Yield resolved and dynamic ability commands in AI-reachable functions."""
        for n in sorted(self.ai):
            f = self.fn[n]
            for c in self.calls_in(f, 'AbilityCommand'):
                if len(c['args']) != 2: continue
                first = literal(c['args'][0])
                if first is not None:
                    yield dict(f=f, c=c, ability=first.lower(), cmds=self.resolve(f, c['args'][1]), dynamic=False)
                else:
                    abilities = self.resolve(f, c['args'][0])
                    if abilities:
                        for a in abilities:
                            yield dict(f=f, c=c, ability=a, cmds=self.resolve(f, c['args'][1]), dynamic=False)
                    else:
                        yield dict(f=f, c=c, ability=None, cmds=set(), dynamic=True)


def affected(cat, up, cache):
    k = up.lower()
    if k in cache: return cache[k]
    out = set(); seen = set()
    while k and k not in seen:
        seen.add(k)
        u = cat['upgrades'].get(k)
        if not u: break
        out.update(x.lower() for x in u['units'])
        k = u.get('parent')
    cache[up.lower()] = out
    return out


def lineage(cat, unit):
    k = unit.lower(); out = []
    facts = _facts()
    while k and k not in out:
        out.append(k)
        u = cat['units'].get(k)
        p = u.get('parent') if u else None
        if not p:
            fu = facts.get(k)
            p = fu.lower() if fu else None
        k = p
    return out


_FACTS = None
def _facts():
    global _FACTS
    if _FACTS is None:
        p = os.path.join(HERE, '..', 'lib', 'sc2forge', 'data', 'unit_facts.json')
        with open(p, encoding='utf-8') as fh:
            d = json.load(fh)['units']
        _FACTS = {k.lower(): (v.get('parent') or '') for k, v in d.items()}
    return _FACTS


def queries_level(an, text, extra=None):
    if LEVEL.search(text): return True
    called = [n for n in re.findall(r'\b(\w+)\s*\(', text) if n in an.fn]
    for n in an.reach(called):
        if LEVEL.search(an.fn[n]['body']): return True
    return False


def enclosing_blocks(an, f, pos):
    """Blocks enclosing pos, innermost first."""
    sc = an.sc; stack = [f['body_start']]
    for i in range(f['body_start'] + 1, pos):
        ch = sc.m[i]
        if ch == '{': stack.append(i)
        elif ch == '}':
            if len(stack) > 1: stack.pop()
    return list(reversed(stack))


def guarded(an, f, pos, conditions):
    sc = an.sc
    enclosing_conditions = [c for c in conditions if c['func'] is f and c['start'] <= pos <= c['end']]
    for c in enclosing_conditions:
        cond = c['cond']
        if queries_level(an, cond): return True
        # Boolean local variables assigned from an upgrade query.
        for ident in re.findall(r'\b[A-Za-z_]\w*\b', cond):
            for m in re.finditer(r'\b' + re.escape(ident) + r'\s*=(?!=)\s*([^;]+);', sc.s[f['body_start']:c['pos']]):
                if queries_level(an, m.group(1)): return True
    # Early exits in enclosing blocks: if (complete) { continue; } or return.
    for c in conditions:
        if c['func'] is not f or c['pos'] >= pos: continue
        if not re.search(r'\b(?:continue|return)\b', c['body']): continue
        blocks = enclosing_blocks(an, f, pos)
        if c['pos'] < f['body_start']: continue
        cblocks = enclosing_blocks(an, f, c['pos'])
        if cblocks and cblocks[0] in blocks and queries_level(an, c['cond']):
            return True
    # A wrapper can issue the caller's command; the caller must then hold the guard.
    ps = an.params(f)
    body = f['body']
    for p in ps:
        if p and re.search(r'\babilcmd\b[^,;]*\b' + re.escape(p) + r'\b', f['args']):
            return True
    return False


def dynamic_research(an, entry, commands):
    """Research abilities referenced by a dynamic research order and its data/helpers."""
    sc = an.sc; f = entry['f']; research = an.cat['research']
    related = an.reach([f['name']])
    # Wrappers may receive the command; callers are handled through direct AbilityCommand occurrences.
    text = '\n'.join(an.fn[n]['body'] for n in related)
    ids = set(re.findall(r'\b[A-Za-z_]\w*\b', AI.strip(text, strings=True)))
    extra = []
    initializer_re = re.compile(r'\b([A-Za-z_]\w*)\s*(?:\[[^\]]*\])+\s*=')
    for n, g in an.fn.items():
        if n in related: continue
        assigned = set(initializer_re.findall(AI.strip(g['body'], strings=True)))
        if not (assigned & ids): continue
        # Only initializers reached by the AI, or called through another initializer.
        if n in an.ai:
            extra.append(g)
    refs = set()
    for chunk in [text] + [g['body'] for g in extra]:
        for s in re.findall(r'"((?:\\.|[^"\\])*)"', chunk):
            if s.lower() in research:
                refs.add(s.lower())
    if not refs:
        return set()
    # Global tables of the whole research catalogue must not make unrelated dynamic orders look like research.
    # Require either a research name in the function itself or a research/upgrade name in related functions or data.
    context = ' '.join(related) + ' ' + text
    if not re.search(r'research|upgrade|res\b|Rs[A-Z]|_rs|tech', context, re.I):
        return set()
    covered = set()
    texts = '\n'.join([text] + [g['body'] for g in extra])
    strings = re.findall(r'"((?:\\.|[^"\\])*)"', texts)
    low = {s.lower() for s in strings}
    for ab in refs:
        for cmd, up in research[ab]['cmds'].items():
            u = up.lower()
            if u in low:
                covered.add((ab, up)); continue
            # Generated level names: "XLevel" + IntToString(n)
            m = re.match(r'(.+level)\d+$', u)
            if m and m.group(1) in low:
                covered.add((ab, up)); continue
    return covered


def research_findings(scripts, files=None, notes=''):
    if isinstance(scripts, str): scripts = [scripts]
    an = Analysis(scripts, files)
    sc = an.sc; cat = an.cat
    if not an.ai: return []
    commands = list(an.commands())
    produced = {}
    for e in commands:
        a = e['ability']
        if a and a in cat['train']:
            for cmd in e['cmds']:
                for u in cat['train'][a]['cmds'].get(cmd, []):
                    # Morphs of buildings are not army production.
                    if cat['units'].get(u.lower(), {}).get('abils') and u.lower() in research_buildings_cache(cat):
                        continue
                    produced.setdefault(u.lower(), sc.line(e['c']['pos']))
    for n in sorted(an.ai):
        f = an.fn[n]
        for c in an.calls_in(f, 'UnitCreate'):
            if len(c['args']) >= 2:
                for u in an.resolve(f, c['args'][1]):
                    produced.setdefault(u, sc.line(c['pos']))
    produced = {u: ln for u, ln in produced.items() if u not in WORKERS}

    # Don't count registration-only commands; AI functions use AbilityCommand to build orders.
    research = cat['research']
    covered = set(); sites = []; fixed = []
    for e in commands:
        if not e['dynamic'] and e['ability'] in research:
            ab = e['ability']; sites.append(e)
            for cmd in e['cmds']:
                if cmd in research[ab]['cmds']:
                    covered.add((ab, research[ab]['cmds'][cmd]))
                    fixed.append((e, research[ab]['cmds'][cmd]))
        elif e['dynamic']:
            got = dynamic_research(an, e, commands)
            if got:
                covered |= got
                sites.append(e)

    rows = []
    note_text = notes + '\n' + re.sub(r'(?m)^\s*//\s*', '', '\n'.join(scripts))
    ov = overrides(note_text, 'AI_RESEARCH_OK')
    def add(st, subject, msg):
        why = overridden(ov, subject)
        if why:
            rows.append(('PASS', '%s: accepted by AI_RESEARCH_OK :: %s' % (subject, why)))
        else:
            rows.append((st, msg + ' (%s)' % RULE))

    # Available upgrades for produced units. Group multi-level lines by their base upgrade.
    cache = {}
    lines = collections.OrderedDict()
    for ab, a in research.items():
        for cmd, up in a['cmds'].items():
            base = re.sub(r'Level\d+$', '', up, flags=re.I)
            key = (ab, base.lower())
            d = lines.setdefault(key, dict(ab=ab, base=base, ups=[], units=set(), kind=category(up)))
            if up not in d['ups']: d['ups'].append(up)
            aff = affected(cat, up, cache)
            for u in produced:
                if any(x in aff for x in lineage(cat, u)):
                    d['units'].add(u)

    researched_ups = {u.lower() for _, u in covered}
    missing_units = collections.OrderedDict()
    for key, d in lines.items():
        if not d['units']: continue
        done = [u for u in d['ups'] if u.lower() in researched_ups]
        if not done:
            if d['kind'] in ('weapon', 'armor'):
                add('FAIL', d['base'], 'script line %d: AI produces %s but never researches %s (%s)'
                    % (min(produced[u] for u in d['units']), ', '.join(sorted(d['units'])[:5]),
                       d['base'], d['kind']))
            else:
                missing_units[key] = d
        elif len(d['ups']) > 1 and len(done) == 1:
            # A fixed order for only one level leaves the remaining levels unused.
            add('FAIL', d['base'], 'AI researches only %s of the multi-level line %s; check the current level and order the next level'
                % (done[0], d['base']))

    if missing_units:
        total_unit = sum(1 for d in lines.values() if d['units'] and d['kind'] == 'unit')
        names = [d['base'] for d in missing_units.values()]
        # No unit-specific research at all is a failure; partial coverage is reported for review.
        if len(missing_units) == total_unit:
            for d in missing_units.values():
                add('FAIL', d['base'], 'script line %d: AI produces %s but never researches its unit upgrade %s'
                    % (min(produced[u] for u in d['units']), ', '.join(sorted(d['units'])[:5]), d['base']))
        else:
            remaining = [d['base'] for d in missing_units.values() if not overridden(ov, d['base'])]
            if remaining:
                add('WARN', 'unit-upgrades', 'AI leaves unit upgrades for its produced units unresearched: ' + ', '.join(remaining))

    conditions = list(sc.conditions('if'))
    for e, up in fixed:
        f = e['f']; pos = e['c']['pos']
        ok = guarded(an, f, pos, conditions)
        if not ok and an.params(f):
            # Check callers when a wrapper receives the ability or command.
            callers = []
            for n in an.ai:
                for c in an.calls_in(an.fn[n], f['name']):
                    callers.append((an.fn[n], c['pos']))
            if callers and all(guarded(an, cf, cp, conditions) for cf, cp in callers):
                ok = True
        if not ok:
            add('FAIL', up, 'script line %d: %s orders %s without checking the current upgrade level; query TechTreeUpgradeCount first and choose the next level'
                % (sc.line(pos), f['name'], up))

    if sites:
        related = set()
        for e in sites:
            related |= an.reach([e['f']['name']])
            related.add(e['f']['name'])
        # Include direct callers, which may prepare the building or log the result.
        direct = {e['f']['name'] for e in sites}
        callers = {n for n in an.ai if any(x in direct for x in an.graph.get(n, []))}
        context = set(related) | callers
        for c in callers:
            context |= an.reach([c])
        # Limit logging evidence to functions that mention research or are a research site,
        # while allowing generic logger calls from those functions.
        logged_success = False; logged_failure = False; any_log = False
        texts = []
        for n in context:
            body = an.fn[n]['body']
            if n not in direct and not re.search(r'research|upgrade|res_|_rs|research|Rs[A-Z]', n + body, re.I):
                continue
            for c in an.calls_in(an.fn[n]):
                if not LOG.match(c['name'] + '('): continue
                argtext = ', '.join(c['args'])
                if c['name'].startswith('BankValueSet') or re.search(r'log|record', c['name'], re.I):
                    if re.search(r'research|upgrade', argtext + ' ' + n, re.I) or n in direct:
                        any_log = True
                        texts.append(argtext)
        whole = ' '.join(texts)
        logged_success = bool(re.search(r'done|success|complete|finish|\bok\b|start', whole, re.I))
        logged_failure = bool(re.search(r'fail|reject|error|cancel|not started|timeout|timed out', whole, re.I))
        first = min(e['c']['pos'] for e in sites)
        if not any_log:
            add('FAIL', 'logging', 'script line %d: AI research outcomes are not logged; log success and failure with a reason to the existing log' % sc.line(first))
        elif not (logged_success and logged_failure):
            add('FAIL', 'logging', 'script line %d: AI research log does not record both success and failure; record each outcome and the failure reason' % sc.line(first))
        elif not re.search(r'\bBank(?:ValueSet\w*|Save)\s*\(', sc.m):
            add('WARN', 'logging', 'script line %d: AI research is logged, but the script writes no bank log' % sc.line(first))

        # Building selection: taking only the first matching building misses other idle research buildings.
        buildings = {}
        for uk, u in cat['units'].items():
            buildings[uk] = set(u.get('abils', []))
        for n in list(buildings):
            for p in lineage(cat, n)[1:]:
                if cat['units'].get(p):
                    buildings[n] |= set(cat['units'][p].get('abils', []))
        limited = []; scanned = 0
        building_functions = {e['f']['name'] for e in sites}
        # Direct helpers of research functions that find research buildings.
        for e in sites:
            for n in an.graph.get(e['f']['name'], []):
                if e['dynamic'] or re.search(r'research|upgrade|res_|_rs|building|idle', n, re.I):
                    building_functions |= {x for x in an.reach([n]) if re.search(r'research|upgrade|res_|_rs|building|idle', x, re.I)}
        for n in sorted(building_functions):
            f = an.fn[n]
            for c in an.calls_in(f, 'UnitGroup'):
                if len(c['args']) >= 5:
                    ty = literal(c['args'][0])
                    is_res = ty is not None and bool(buildings.get(ty.lower()))
                    if not is_res: continue
                    scanned += 1
                    if sc.val(c['args'][4]) == '1':
                        limited.append((n, c['pos']))
        if limited:
            # A limited lookup is acceptable if a loop, or another unlimited lookup of research buildings, is used by this research site.
            per = collections.defaultdict(list)
            for n, pos in limited: per[n].append(pos)
            for n, ps in per.items():
                f = an.fn[n]
                unlimited = any(
                    len(c['args']) >= 5 and sc.val(c['args'][4]) != '1'
                    and (literal(c['args'][0]) or '').lower() in buildings
                    and buildings[(literal(c['args'][0]) or '').lower()]
                    for c in an.calls_in(f, 'UnitGroup'))
                if not unlimited:
                    add('FAIL', 'buildings', 'script line %d: %s considers only the first research building; iterate over all owned research buildings'
                        % (sc.line(ps[0]), n))

    out = []
    for r in rows:
        if r not in out: out.append(r)
    return out


def research_buildings_cache(cat):
    key = '_research_buildings'
    if key not in cat:
        rs = set(cat['research'])
        cat[key] = {u for u, d in cat['units'].items() if set(d.get('abils', [])) & rs}
    return cat[key]


def mod_findings(files, path):
    import types
    try:
        c = types.SimpleNamespace(files=files, script='', manifest={}, dir=os.path.dirname(os.path.abspath(path)), path=path)
        return [r for r in research_findings(AI.context_scripts(c), files, notes_of(c)) if r[0] != 'PASS']
    except Exception as ex:
        return [('FAIL', '%s AI research check could not read the mod: %s; fix the data or script' % (RULE, ex))]


def register():
    from checks import check

    @check('ai_research', [RULE], 'static')
    def ai_research(c):
        """Custom AI researches weapon, armor and unit upgrades for the units it produces, checks current levels, uses all research buildings and logs outcomes."""
        files = {k: (v if isinstance(v, bytes) else str(v).encode()) for k, v in (getattr(c, 'files', {}) or {}).items()}
        return AI.result(research_findings(AI.context_scripts(c), files, notes_of(c)),
                         'no missing AI research, unchecked research level or unlogged AI research found')


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(2)
    sources = []
    folder = {}
    for path in sys.argv[1:]:
        if os.path.isdir(path):
            for root, ds, fs in os.walk(path):
                for n in fs:
                    if n.lower() in ('abildata.xml', 'upgradedata.xml', 'unitdata.xml'):
                        p = os.path.join(root, n)
                        with open(p, 'rb') as fh: folder[p] = fh.read()
        else:
            with open(path, encoding='utf-8', errors='replace') as fh: sources.append(fh.read())
    rows = research_findings(sources, folder)
    for st, msg in rows: print('%s %s' % (st, msg))
    sys.exit(1 if any(st == 'FAIL' for st, _ in rows) else 0)
else:
    import checks as _checks  # noqa: F401
    if hasattr(_checks, 'check'):
        register()
