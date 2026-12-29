"""GEN-MORPH-02: upgraded or morphed buildings keep the unlocks of the previous building.
Static only; a pass does not prove the behaviour in game."""
import copy, functools, gzip, json, os, re
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
MORPHS = ('CAbilMorph', 'CAbilMorphPlacement')
PRODUCTION = ('CAbilTrain', 'CAbilWarpTrain', 'CAbilBuild', 'CAbilMorph', 'CAbilMorphPlacement')
FAMILIES = ('unit', 'abil', 'req', 'node')


def family(tag):
    if tag == 'CUnit':
        return 'unit'
    if tag.startswith('CAbil'):
        return 'abil'
    if tag == 'CRequirement':
        return 'req'
    if tag.startswith('CRequirement'):
        return 'node'
    return None


def empty():
    return {f: {} for f in FAMILIES}


@functools.lru_cache(maxsize=1)
def stock():
    with gzip.open(os.path.join(HERE, 'data', 'stock_morph_unlocks.json.gz'), 'rt', encoding='utf-8') as f:
        return json.load(f)['stacks']


def slot(arr, c, kind):
    idx = c.get('index')
    if idx is not None:
        return idx
    # Without an index a removal by value names the entry to remove.
    if c.get('removed') == '1':
        v = c.get('Link') if kind == 'AbilArray' else c.get('value')
        for k, old in arr.items():
            if old and old == v:
                return k
    k = len(arr)
    while str(k) in arr:
        k += 1
    return str(k)


def set_array(arr, c, kind, attr):
    k = slot(arr, c, kind)
    if c.get('removed') == '1':
        arr[k] = ''
    elif c.get(attr) is not None:
        arr[k] = c.get(attr)
    else:
        arr.setdefault(k, '')


def split(v):
    return [x.strip() for x in (v or '').split(',') if x.strip()]


def initial(tag):
    return dict(tag=tag)


def apply(cat, e):
    """Apply one catalog element. Parent data is copied when a new entry is created."""
    fam = family(e.tag)
    i = e.get('id')
    if not fam or not i:
        return
    items = cat[fam]
    parent = e.get('parent')
    owned = cat.get('_owned')
    if i not in items:
        items[i] = copy.deepcopy(items[parent]) if parent and parent in items else initial(e.tag)
        items[i]['tag'] = e.tag
        if owned is not None:
            owned.add((fam, i))
    elif owned is not None and (fam, i) not in owned:
        items[i] = copy.deepcopy(items[i])
        owned.add((fam, i))
    d = items[i]
    if fam == 'unit':
        for c in e:
            if c.tag == 'Attributes' and c.get('index') == 'Structure':
                d['structure'] = c.get('value') == '1' and c.get('removed') != '1'
            elif c.tag == 'TechAliasArray':
                set_array(d.setdefault('aliases', {}), c, c.tag, 'value')
            elif c.tag == 'AbilArray':
                set_array(d.setdefault('abil', {}), c, c.tag, 'Link')
    elif fam == 'abil':
        for c in e:
            if c.tag == 'InfoArray':
                infos = d.setdefault('info', {})
                if c.get('index') is not None:
                    k = c.get('index')
                else:
                    k = slot(infos, c, c.tag)
                if c.get('removed') == '1':
                    infos[k] = {}
                    continue
                x = infos.setdefault(k, {})
                if e.tag in MORPHS or e.tag == 'CAbilBuild':
                    if c.get('Unit') is not None:
                        x['target'] = c.get('Unit')
                if e.tag == 'CAbilResearch' and c.get('Upgrade') is not None:
                    x['target'] = c.get('Upgrade')
                for z in c:
                    if z.tag == 'Unit' and z.get('value') is not None and e.tag in ('CAbilTrain', 'CAbilWarpTrain'):
                        if z.get('index') in (None, '0') or not x.get('target'):
                            x['target'] = z.get('value')
                    elif z.tag == 'Button' and z.get('Requirements') is not None:
                        x['req'] = z.get('Requirements')
                    elif z.tag == 'Requirements' and z.get('value') is not None:
                        x['req2'] = z.get('value')
                if c.get('Requirements') is not None:
                    x['req2'] = c.get('Requirements')
            elif c.tag == 'InfoArrayUnmorph':
                if c.get('removed') == '1':
                    d.pop('unmorph', None)
                elif c.get('Unit'):
                    d['unmorph'] = c.get('Unit')
            elif c.tag == 'CmdButtonArray' and c.get('Requirements') is not None:
                d.setdefault('cmd', {})[c.get('index') or 'Execute'] = c.get('Requirements')
            elif c.tag == 'Requirements' and c.get('value') is not None:
                d.setdefault('cmd', {})['Ability'] = c.get('value')
    elif fam == 'req':
        for c in e:
            if c.tag == 'NodeArray':
                k = c.get('index') or 'Use'
                if c.get('removed') == '1':
                    d.setdefault('nodes', {})[k] = ''
                elif c.get('Link') is not None:
                    d.setdefault('nodes', {})[k] = c.get('Link')
    elif fam == 'node':
        for c in e:
            if c.tag == 'Count':
                if c.get('removed') == '1':
                    d['count'] = {}
                else:
                    d.setdefault('count', {}).update({k: v for k, v in c.attrib.items() if k in ('Link', 'State')})
            elif c.tag == 'OperandArray':
                set_array(d.setdefault('ops', {}), c, c.tag, 'value')
            elif c.tag == 'Link' and c.get('value') is not None:
                d['link'] = c.get('value')


def values(arr):
    return [v for v in (arr or {}).values() if v]



def ordered(arr):
    def key(k):
        return (0, int(k), '') if str(k).isdigit() else (1, 0, str(k))
    return [(k, arr[k]) for k in sorted(arr, key=key)]


def short(xs, n=5):
    xs = list(dict.fromkeys(xs))
    return ', '.join(xs[:n]) + (' and %d more' % (len(xs) - n) if len(xs) > n else '')


def local_entries(files):
    out = []
    for name in sorted(files):
        n = name.replace(chr(92), '/').lower()
        if not n.endswith('.xml') or '/gamedata/' not in '/' + n:
            continue
        try:
            root = ET.fromstring(files[name])
        except ET.ParseError:
            continue  # existing checks report malformed XML
        out.extend(e for e in root if family(e.tag) and e.get('id'))
    return out


def stack_name(files):
    for n, b in files.items():
        if n.replace(chr(92), '/').lower() == 'documentinfo':
            doc = b.decode('utf-8-sig', 'replace') if isinstance(b, (bytes, bytearray)) else str(b)
            doc = doc.lower().replace(chr(92), '/')
            if 'campaigns/liberty' in doc and 'voidmulti' not in doc:
                return 'liberty_campaign'
    return 'multiplayer'


def requirement_uses(cat):
    """Map requirement id to the commands that use it: (kind, description)."""
    uses = {}
    for aid, a in sorted(cat['abil'].items()):
        tag = a['tag']
        for k, x in ordered(a.get('info', {})):
            target = x.get('target')
            if not target:
                continue
            kind = 'research' if tag == 'CAbilResearch' else 'production' if tag in PRODUCTION else 'other'
            for r in split(x.get('req')) + split(x.get('req2')):
                uses.setdefault(r, []).append((kind, '%s (%s.%s)' % (target, aid, k)))
        for k, v in sorted(a.get('cmd', {}).items()):
            kind = 'other'
            desc = '%s,%s' % (aid, k)
            if k in ('Execute', 'Ability'):
                targets = [x.get('target') for _, x in ordered(a.get('info', {})) if x.get('target')]
                if targets and tag in PRODUCTION:
                    kind = 'production'
                    desc = '%s (%s)' % (short(targets, 3), aid)
                elif targets and tag == 'CAbilResearch':
                    kind = 'research'
                    desc = '%s (%s)' % (short(targets, 3), aid)
            for r in split(v):
                uses.setdefault(r, []).append((kind, desc))
    return uses


def children(cat, nid):
    n = cat['node'].get(nid)
    if not n:
        return []
    return [v for v in values(n.get('ops')) if v in cat['node']]


def reachable(cat, start):
    seen = set()
    todo = [start] if start else []
    while todo:
        n = todo.pop()
        if n in seen or n not in cat['node']:
            continue
        seen.add(n)
        todo.extend(children(cat, n))
    return seen


def names(cat, u):
    d = cat['unit'].get(u) or {}
    return {u} | set(values(d.get('aliases')))


def counts(cat, nid, u):
    n = cat['node'].get(nid) or {}
    if n.get('tag') == 'CRequirementCountUnit':
        link = (n.get('count') or {}).get('Link')
    elif n.get('tag') == 'CRequirementAllowUnit':
        link = n.get('link')
    else:
        return False
    return bool(link) and link in names(cat, u)


NEGATIVE = ('CRequirementNot', 'CRequirementLT', 'CRequirementLTE', 'CRequirementEq')


def polarity(cat, start, wanted):
    """Polarities (True = positive, False = negated) of the paths from start to wanted."""
    found = set()
    seen = set()

    def walk(n, pos):
        if (n, pos) in seen or n not in cat['node']:
            return
        seen.add((n, pos))
        if n == wanted:
            found.add(pos)
            return
        node = cat['node'][n]
        for c in children(cat, n):
            inv = False
            if node['tag'] in NEGATIVE:
                ops = values(node.get('ops'))
                # A comparison with another nonconstant operand is uncertain; keep positive severity.
                if node['tag'] == 'CRequirementNot':
                    inv = True
                elif len(ops) == 2 and ops[0] == c and re.fullmatch(r'-?\d+(?:\.\d+)?', ops[1]):
                    limit = float(ops[1])
                    inv = node['tag'] != 'CRequirementEq' or limit == 0
            walk(c, (not pos) if inv else pos)

    walk(start, True)
    return found


def accepts(cat, start, u, a, b):
    """Evaluate whether building u can satisfy the expression. Unrelated prerequisites are assumed
    available for AND, and unrelated alternatives do not count as substitutes for OR."""
    cache = {}

    def dependent(n, seen=()):
        if not n or n not in cat['node'] or n in seen:
            return False
        if n in cache:
            return cache[n]
        node = cat['node'][n]
        if node['tag'] in ('CRequirementCountUnit', 'CRequirementAllowUnit'):
            r = counts(cat, n, a) or counts(cat, n, b)
        else:
            r = any(dependent(c, seen + (n,)) for c in children(cat, n))
        cache[n] = r
        return r

    def ev(n, seen=()):
        if not dependent(n) or n in seen:
            return None
        node = cat['node'][n]
        tag = node['tag']
        if tag in ('CRequirementCountUnit', 'CRequirementAllowUnit'):
            return counts(cat, n, u)
        vals = [ev(c, seen + (n,)) for c in children(cat, n)]
        vals = [v for v in vals if v is not None]
        if not vals:
            return None
        if tag in ('CRequirementOr', 'CRequirementSum'):
            return any(vals)
        if tag == 'CRequirementNot':
            return not vals[0]
        if tag in NEGATIVE:
            ops = values(node.get('ops'))
            if len(ops) == 2 and re.fullmatch(r'-?\d+(?:\.\d+)?', ops[1]):
                if tag != 'CRequirementEq' or float(ops[1]) == 0:
                    return not vals[0]
        return all(vals)

    return ev(start)


def compatible(cat, start, source, target):
    """An alternative count of the target must cover the same completed state."""
    original = set()
    alternative = set()
    for n in reachable(cat, start):
        node = cat['node'][n]
        if counts(cat, n, source):
            original.add((node.get('count') or {}).get('State') or '')
        if counts(cat, n, target) and not counts(cat, n, source):
            alternative.add((node.get('count') or {}).get('State') or '')
    if not alternative:
        return True
    for s in original:
        if s in alternative:
            return True
        # QueuedOrBetter also counts completed buildings.
        if (s in ('', 'CompleteOnly')) and 'QueuedOrBetter' in alternative:
            return True
    return False


def offered(cat, u):
    research = {}
    production = {}
    morphs = {}
    d = cat['unit'].get(u) or {}
    for aid in values(d.get('abil')):
        a = cat['abil'].get(aid)
        if not a:
            continue
        tag = a['tag']
        for _, x in ordered(a.get('info', {})):
            t = x.get('target')
            if not t:
                continue
            if tag == 'CAbilResearch':
                research.setdefault(t, aid)
            elif tag in ('CAbilTrain', 'CAbilWarpTrain', 'CAbilBuild'):
                production.setdefault(t, aid)
            elif tag in MORPHS:
                morphs.setdefault(t, aid)
    return research, production, morphs


def morph_pairs(cat, base, entries):
    units, abils = cat['unit'], cat['abil']
    users = {}
    for u, d in units.items():
        for aid in set(values(d.get('abil'))):
            a = abils.get(aid)
            if a and a['tag'] in MORPHS:
                users.setdefault(aid, []).append(u)
    local = {f: set() for f in FAMILIES}
    for e in entries:
        local[family(e.tag)].add(e.get('id'))

    pairs = []
    unknown = []
    for aid in sorted(local['abil'] | set(users)):
        a = abils.get(aid)
        if not a or a['tag'] not in MORPHS:
            continue
        old = base['abil'].get(aid)
        stages = [x.get('target') for _, x in ordered(a.get('info', {})) if x.get('target')]
        old_targets = {x.get('target') for x in (old or {}).get('info', {}).values() if x.get('target')}
        custom = old is None
        for pos, target in enumerate(stages):
            sources = sorted(users.get(aid, [])) if pos == 0 else [stages[pos - 1]]
            if custom and not sources:
                unknown.append((aid, target))
            for source in sources:
                if source == target:
                    continue
                if custom or target not in old_targets:
                    pairs.append((aid, source, target, False))
                    continue
                before = base['unit'].get(source)
                had = before is not None and aid in values(before.get('abil'))
                if pos == 0 and not had:
                    pairs.append((aid, source, target, False))
                elif local['req'] or local['node'] or source in local['unit'] or target in local['unit'] or source not in base['unit'] or target not in base['unit']:
                    # Unchanged stock upgrade: only report a loss introduced by changing its data.
                    pairs.append((aid, source, target, True))
    return list(dict.fromkeys(pairs)), unknown


class Analysis:
    def __init__(self, cat):
        self.cat = cat
        self.uses = requirement_uses(cat)
        self.roots = {}
        for rid, r in sorted(cat['req'].items()):
            for mode, start in sorted((r.get('nodes') or {}).items()):
                for n in reachable(cat, start):
                    self.roots.setdefault(n, []).append((rid, mode, start))
        self.by_name = {}
        for nid, n in sorted(cat['node'].items()):
            if n['tag'] == 'CRequirementCountUnit':
                link = (n.get('count') or {}).get('Link')
            elif n['tag'] == 'CRequirementAllowUnit':
                link = n.get('link')
            else:
                continue
            if link:
                self.by_name.setdefault(link, []).append(nid)

    def pair(self, aid, source, target):
        """Findings as (subject, level, message)."""
        cat = self.cat
        out = []
        nodes = sorted({n for name in names(cat, source) for n in self.by_name.get(name, [])})
        for nid in nodes:
            if counts(cat, nid, target):
                continue
            roots = self.roots.get(nid, [])
            if not roots:
                # Unreferenced nodes do not unlock anything.
                continue
            lost = []
            other = []
            affected = []
            fallback = []
            uncertain = False
            for rid, mode, start in roots:
                before = accepts(cat, start, source, source, target)
                after = accepts(cat, start, target, source, target)
                pol = polarity(cat, start, nid)
                # An AND such as Count(A) and Count(B) is false for either form alone,
                # but the old requirement still changes when A becomes B.
                if before is False and after is False and True in pol:
                    uses = self.uses.get(rid, [])
                    affected.append(rid)
                    if mode == 'Use':
                        lost += [desc for kind, desc in uses if kind == 'production']
                        other += [desc for kind, desc in uses if kind != 'production']
                    continue
                if before == after and compatible(cat, start, source, target):
                    continue
                if before == after and not compatible(cat, start, source, target):
                    uncertain = True
                    affected.append(rid)
                    continue
                if pol == {False}:
                    uncertain = True
                    affected.append(rid)
                    continue
                uses = self.uses.get(rid, [])
                affected.append(rid)
                if mode == 'Use':
                    lost += [desc for kind, desc in uses if kind == 'production']
                    other += [desc for kind, desc in uses if kind != 'production']
                elif uses:
                    fallback += [desc for _, desc in uses]
            if not affected:
                continue
            node = cat['node'][nid]
            link = (node.get('count') or {}).get('Link') or node.get('link') or source
            if lost:
                level = 'FAIL'
            else:
                level = 'WARN'
            detail = []
            if lost:
                detail.append('production or construction depends on it: ' + short(lost))
            if other:
                detail.append('research or other commands depend on it: ' + short(other))
            if fallback and not lost and not other:
                detail.append('button visibility depends on it: ' + short(fallback))
            if uncertain and not detail:
                detail.append('verify the negated or different-state condition')
            fix = ('add <TechAliasArray value="%s"/> to %s' % (link, target)
                   if link != source else
                   'count %s as well, for example through a CRequirementOr or CRequirementSum' % target)
            msg = ('requirement node %s counts %s but not %s (requirements: %s)%s; %s'
                   % (nid, source, target, short(affected), '; ' + '; '.join(detail) if detail else '', fix))
            out.append((nid, level, msg))

        sr, sp, _ = offered(cat, source)
        tr, tp, _ = offered(cat, target)
        missing_r = [r for r in sr if r not in tr]
        missing_p = [p for p in sp if p not in tp]
        if missing_r:
            out.append(('research', 'WARN',
                        '%s does not offer research that %s offers: %s; keep this research on the new form '
                        'or move it deliberately and document the move'
                        % (target, source, short(missing_r))))
        if missing_p:
            out.append(('production', 'FAIL',
                        '%s cannot produce or build what %s produces: %s; keep this production on the new form'
                        % (target, source, short(missing_p))))
        return out


def analyze(files, include_stock_changes=True):
    entries = local_entries(files)
    if not any(family(e.tag) in ('unit', 'req', 'node') or e.tag in MORPHS for e in entries):
        return []
    selected = stack_name(files)
    base = stock()[selected]
    cat = {f: dict(base[f]) for f in FAMILIES}
    cat['_owned'] = set()
    for e in entries:
        apply(cat, e)
    pairs, unknown = morph_pairs(cat, base, entries)
    relevant = []
    for aid, source, target, existing in pairs:
        su, tu = cat['unit'].get(source), cat['unit'].get(target)
        if su is not None and tu is not None and su.get('structure') and tu.get('structure'):
            relevant.append((aid, source, target, existing))
    if not relevant:
        return []

    # Follow chains as well, so the last form keeps the unlocks of the first form.
    seen_pairs = {(s, t) for _, s, t, _ in relevant}
    queue = list(relevant)
    nexts = {}
    for aid, s, t, existing in relevant:
        nexts.setdefault(s, []).append((aid, t, existing))
    qi = 0
    while qi < len(queue):
        aid, s, t, existing = queue[qi]
        qi += 1
        for naid, nt, nexisting in nexts.get(t, []):
            if nt != s and (s, nt) not in seen_pairs:
                seen_pairs.add((s, nt))
                row = (naid, s, nt, existing and nexisting)
                queue.append(row)
                relevant.append(row)

    analysis = Analysis(cat)
    baseline = None
    out = []
    reported = set()
    for aid, source, target, existing in relevant:
        rows = analysis.pair(aid, source, target)
        if not rows:
            continue
        if existing:
            if not include_stock_changes or source not in base['unit'] or target not in base['unit']:
                continue
            if baseline is None:
                baseline = Analysis(base)
            previous = {subj for subj, _, _ in baseline.pair(aid, source, target)}
            rows = [r for r in rows if r[0] not in previous]
        for subject, level, msg in rows:
            key = (source, target, subject)
            if key in reported:
                continue
            reported.add(key)
            out.append((aid, source, target, subject, level, msg))
    return out


def unlock_findings(files, notes=''):
    from checks_display_morph import exceptions
    allowed = exceptions(notes, 'MORPH_UNLOCKS_OK')
    out = []
    for aid, source, target, subject, level, msg in analyze(files):
        keys = ('%s/%s/%s' % (source, target, subject), '%s/%s' % (aid, target), '%s/%s' % (source, target))
        reason = next((allowed[k] for k in keys if k in allowed), None)
        prefix = 'GEN-MORPH-02 %s: %s -> %s' % (aid, source, target)
        if reason:
            out.append(('PASS', '%s %s: documented exception :: %s' % (prefix, subject, reason)))
        else:
            out.append((level, '%s: %s; or document MORPH_UNLOCKS_OK: %s :: <reason>'
                        % (prefix, msg, keys[0])))
    return out


def mod_findings(files, path):
    from checks_display_morph import notes_for
    return unlock_findings(files, notes_for(path, files))


from checks import check  # noqa: E402


@check('morph_keeps_unlocks', ['GEN-MORPH-02'], 'static')
def morph_keeps_unlocks(c):
    """Buildings created by a morph or upgrade keep the unlocks, production and research of the previous building."""
    return mod_findings(c.files, c.path) or [('PASS', 'morphed buildings keep the unlocks of their previous buildings')]
