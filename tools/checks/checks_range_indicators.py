#!/usr/bin/env python3
"""GEN-RANGE-01: check that range indicators are owner-only and hidden from the minimap unless documented."""
import copy, gzip, json, os, re, sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path[:0] = [p for p in (HERE, TOOLS, os.path.join(TOOLS, 'lib')) if p not in sys.path]
RULE = 'GEN-RANGE-01'
DATA_PATH = os.path.join(HERE, 'data', 'stock_range_indicators.json.gz')
GROUPS = ('Self', 'Ally', 'Neutral', 'Enemy')
FILTER_MESSAGES = ('SetFilter', 'SetVisibleTo')
PUBLIC_RADARS = ('SensorTowerRadar', 'XelNagaTowerRange')
RELEVANT = ('Filter', 'FilterPlayers', 'VisibleTo', 'RangeFlags', 'On', 'Remove', 'MinimapIcon')
PLACEMENT_FIELDS = ('PlacementActorModel', 'PlaceholderActorModel')
FIELDS = {'Filter', 'FilterPlayers', 'PlacementActorModel', 'PlaceholderActorModel', 'VisibleTo', 'RangeFlags', 'Icon', 'Model', 'MinimapIcon', 'On', 'Remove', 'BehaviorArray'}
NAME = re.compile(r'(?:^| )(?:range|radius|radar)(?: |$)|(?:area|zone|detection|aura) (?:indicator|ring|circle|splat|visual)|(?:indicator|ring) (?:area|zone)')
_STOCK = None


def decode(b):
    return b.decode('utf-8-sig', 'replace') if isinstance(b, (bytes, bytearray)) else str(b)


def truth(v):
    return str(v).lower() in ('1', 'true')


def name_is_indicator(s):
    if not s:
        return False
    words = re.sub(r'([a-z0-9])([A-Z])', r'\1 \2', s)
    words = re.sub(r'[^A-Za-z0-9]+', ' ', words).lower()
    return bool(NAME.search(words))


def add_entries(target, root):
    for e in root:
        if not isinstance(e.tag, str):
            continue
        k = e.get('id')
        if not k and e.get('default') == '1':
            k = '@' + e.tag
        if not k:
            continue
        if target_kind(e.tag) is None:
            continue
        a = target.get(k)
        if a is None:
            a = target[k] = dict(tag=e.tag, parent=None, ops=[])
        if e.get('parent'):
            a['parent'] = e.get('parent')
        for c in e:
            if c.tag in FIELDS:
                keep = {q: v for q, v in c.attrib.items()}
                if c.tag == 'BehaviorArray':
                    keep = {q: v for q, v in c.attrib.items() if q in ('Link', 'index', 'removed', 'value')}
                a['ops'].append([c.tag, keep])


def target_kind(tag):
    if tag.startswith('CActor'):
        return 'actor'
    if tag == 'CUnit':
        return 'unit'
    if tag == 'CModel':
        return 'model'
    return None


def created_by(d):
    s = (d.get('Send') or '').split()
    if len(s) >= 2 and s[0] == 'Create':
        return s[1]
    return None


def local_event(terms):
    """Creation only while the local player selects, hovers, targets or places."""
    parts = [p.strip() for p in (terms or '').split(';')]
    if not parts or not parts[0]:
        return False
    first = parts[0]
    if re.fullmatch(r'SelectionLocalUpdate\.[^.]+\.Start(?:EditorGround|EditorFlyer)?', first):
        return True
    if re.fullmatch(r'Abil(?:Hover)?\..+\.(?:TargetOn|ButtonHoverOn|HoverOn|Cursor)', first):
        return True
    return 'Selected' in parts[1:]


def unit_behaviors(chain, units):
    out = []
    for k in reversed(chain):
        for t, d in units[k]['ops']:
            if t != 'BehaviorArray':
                continue
            link = d.get('Link', d.get('value'))
            idx = d.get('index', '')
            if idx.isdigit():
                i = int(idx)
                while len(out) <= i:
                    out.append(None)
                if truth(d.get('removed')):
                    out[i] = None
                elif link is not None:
                    out[i] = link
            elif not truth(d.get('removed')) and link:
                out.append(link)
    return out


def split_terms(terms):
    parts = [p.strip() for p in (terms or '').split(';')]
    return parts[0] if parts else ''


def signal_name(terms):
    m = re.fullmatch(r'Signal\.([^.]+)\.(.+)', split_terms(terms))
    return (m.group(1), m.group(2)) if m else None


def sent_signal(d):
    s = (d.get('Send') or '').split()
    return s[1] if len(s) >= 2 and s[0] == 'Signal' else None


def is_tumor(name):
    return bool(re.search(r'creep\s*_?tumor', name or '', re.I))


class Lifecycle:
    """Trace temporary indicators back to selection, local targeting or building placement."""

    def __init__(self, res, actors, bindings=None):
        self.res, self.actors = res, actors
        self.hosts = set()
        self.tumors = set()
        self.placeholders = set()
        self.signals = {}
        self.destroy = {}
        self.host_cache = {}

        for a_id, a in actors.items():
            for t, d in a['ops']:
                if t == 'PlaceholderActorModel' and d.get('value'):
                    self.placeholders.add(d['value'])
        for a_id, a in actors.items():
            for t, d in a['ops']:
                if t == 'PlacementActorModel' and d.get('value'):
                    self.hosts.add(d['value'])
                    if is_tumor(a_id):
                        self.tumors.add(d['value'])
        for a_id, fields in (bindings or {}).items():
            h = fields.get('PlacementActorModel')
            if h:
                self.hosts.add(h)
                if is_tumor(a_id):
                    self.tumors.add(h)
            ph = fields.get('PlaceholderActorModel')
            if ph:
                self.placeholders.add(ph)

        # Resolve only actors that carry relevant raw events or inherit them.
        candidates = set()
        raw = set()
        for a_id, a in actors.items():
            for t, d in a['ops']:
                if t == 'On':
                    send = d.get('Send') or ''
                    if send.startswith('Destroy') or send.startswith('Signal '):
                        raw.add(a_id)
        # Custom descendants can override an existing placement actor; inherited events are resolved below.
        children = {}
        for a_id, a in actors.items():
            if a.get('parent'):
                children.setdefault(a['parent'], []).append(a_id)
        stack = list(raw)
        while stack:
            x = stack.pop()
            if x in candidates:
                continue
            candidates.add(x)
            stack.extend(children.get(x, []))
        for dflt in list(raw):
            if dflt.startswith('@'):
                for a_id, a in actors.items():
                    if '@' + a['tag'] == dflt or dflt == '@CActor':
                        candidates.add(a_id)

        for h in candidates:
            if h.startswith('@'):
                continue
            for ev in res.resolve(h)['events']:
                sig = sent_signal(ev)
                if sig:
                    self.signals.setdefault(sig, []).append((h, ev))
                send = (ev.get('Send') or '').split()
                if send and send[0] == 'Destroy':
                    target = ev.get('Target')
                    if len(send) > 1:
                        target = send[1]
                    if target:
                        self.destroy.setdefault(target, []).append((h, ev))

    def placement(self, h):
        """Return (is placement host, exclusion)."""
        if h not in self.host_cache:
            ch = self.res.chain(h) if h in self.actors else []
            host = any(x in self.hosts or x == 'PlacementModel' for x in ch)
            exclusion = None
            if any(is_tumor(x) for x in ch) or h in self.tumors:
                exclusion = 'creep tumor'
            elif any('Placeholder' in x or (x in self.placeholders and x not in self.hosts and x != 'PlacementModel')
                     for x in ch):
                exclusion = 'placeholder'
            self.host_cache[h] = (host, exclusion)
        return self.host_cache[h]

    def trace(self, h, terms, ending=False, seen=()):
        """Origins of an event: a set of ('placement', host, exclusion) or ('local', term, None).
        Unknown or persistent origins are ('persistent', description, None)."""
        first = split_terms(terms)
        if not ending:
            if local_event(terms):
                return {('local', first, None)}
            if first == 'ActorCreation':
                host, ex = self.placement(h)
                if host:
                    return {('placement', h, ex)}
            m = re.fullmatch(r'ActorCreation\.(.+)', first)
            if m:
                host, ex = self.placement(m.group(1))
                if host:
                    return {('placement', m.group(1), ex)}
        else:
            if re.fullmatch(r'SelectionLocalUpdate\.[^.]+\.Stop', first):
                return {('local', first, None)}
            if re.fullmatch(r'Abil(?:Hover)?\..+\.(?:TargetOff|ButtonHoverOff|HoverOff|CursorOff|CursorOut|Stop)', first):
                return {('local', first, None)}
            if first == 'ActorDestruction':
                host, ex = self.placement(h)
                if host:
                    return {('placement', h, ex)}
            m = re.fullmatch(r'ActorDestruction\.(.+)', first)
            if m:
                host, ex = self.placement(m.group(1))
                if host:
                    return {('placement', m.group(1), ex)}

        sig = signal_name(terms)
        if sig and sig not in seen:
            sender_filter, name = sig
            senders = [(s, ev) for s, ev in self.signals.get(name, [])
                       if sender_filter == '*' or sender_filter == s]
            if senders:
                out = set()
                for s, ev in senders:
                    out |= self.trace(s, ev.get('Terms', ''), ending, seen + (sig,))
                return out
        return {('persistent', '%s: %s' % (h, terms or 'unknown event'), None)}

    def creations(self, k, creators_raw):
        out = []
        for ev in self.res.resolve(k)['events']:
            if ev.get('Send') == 'Create':
                out.append((k, ev.get('Terms', ''), self.trace(k, ev.get('Terms', ''))))
        for h, terms in creators_raw:
            out.append((h, terms, self.trace(h, terms)))
        return out

    def endings(self, k):
        out = set()
        for ev in self.res.resolve(k)['events']:
            send = (ev.get('Send') or '').split()
            if send[:1] == ['Destroy'] and ev.get('Target') in (None, '', k, '_Self'):
                out |= self.trace(k, ev.get('Terms', ''), ending=True)
        for h, ev in self.destroy.get(k, []):
            out |= self.trace(h, ev.get('Terms', ''), ending=True)
        return out


class Resolver:
    def __init__(self, actors, units, models):
        self.actors, self.units, self.models = actors, units, models

    def chain(self, k):
        out = []
        def visit(x):
            if not x or x not in self.actors or x in out:
                return
            a = self.actors[x]
            if a.get('parent'):
                visit(a['parent'])
            else:
                if x != '@CActor':
                    visit('@CActor')
                d = '@' + a['tag']
                if x != d:
                    visit(d)
            if x not in out:
                out.append(x)
        visit(k)
        return out

    def resolve(self, k):
        st = dict(tag=self.actors[k]['tag'], Filter={}, VisibleTo={}, RangeFlags={}, models=[], icons=[], events=[], minimap_icon='')
        for x in self.chain(k):
            for t, d in self.actors[x]['ops']:
                if t in ('Filter', 'VisibleTo', 'RangeFlags'):
                    idx = d.get('index')
                    if idx:
                        st[t][idx] = False if truth(d.get('removed')) else truth(d.get('value'))
                elif t == 'MinimapIcon':
                    st['minimap_icon'] = '' if truth(d.get('removed')) else d.get('value', '')
                elif t in ('Model', 'Icon'):
                    v = d.get('value', '')
                    lst = st['models' if t == 'Model' else 'icons']
                    lst[:] = [v] if v else []
                elif t == 'On':
                    idx = d.get('index', '')
                    ev = {q: v for q, v in d.items() if q != 'index'}
                    if idx.isdigit():
                        i = int(idx)
                        while len(st['events']) <= i:
                            st['events'].append({})
                        if truth(d.get('removed')):
                            st['events'][i] = {}
                        else:
                            st['events'][i].update(ev)
                    elif not truth(d.get('removed')):
                        st['events'].append(ev)
                elif t == 'Remove':
                    # Remove describes an event to disable; never make an unidentified event disappear.
                    match = {q: v for q, v in d.items() if q in ('Terms', 'Send', 'Target')}
                    if match:
                        for ev in st['events']:
                            if ev and all(ev.get(q) == v for q, v in match.items()):
                                ev.clear()
        st['events'] = [e for e in st['events'] if e]
        return st

    def is_placement_host(self, k):
        return any(x in ('PlacementModel', 'PlaceholderModel') for x in self.chain(k))

    def is_indicator(self, k):
        a = self.actors.get(k)
        if not a:
            return False
        if a['tag'] == 'CActorRange':
            return True
        if a['tag'] not in ('CActorSplat', 'CActorModel', 'CActorModelSimple', 'CActorTerrainModel'):
            return False
        if name_is_indicator(k):
            return True
        ch = self.chain(k)
        for x in ch:
            ax = self.actors[x]
            if not x.startswith('@') and x != k and name_is_indicator(x):
                return True
            if x in ('PowerVisual', 'PowerVisualLow'):
                return True
        st = self.resolve(k)
        for v in st['icons'] + st['models']:
            low = v.replace('/', '\\').lower().split('\\')[-1]
            if re.match(r'radaricon\d*\.', low):
                return True
            if name_is_indicator(v):
                return True
            m = self.models.get(v)
            seen = set()
            while m and v not in seen:
                seen.add(v)
                for t, d in m['ops']:
                    if t == 'Model':
                        base = d.get('value', '').replace('/', '\\').split('\\')[-1]
                        if name_is_indicator(os.path.splitext(base)[0]):
                            return True
                v = m.get('parent')
                m = self.models.get(v)
        return False


def viewers(st):
    f = st['Filter']
    if f.get('All'):
        hidden = set(GROUPS)
    else:
        hidden = {g for g in GROUPS if f.get(g)}
    out = set(GROUPS) - hidden
    v = st['VisibleTo']
    if v.get('All'):
        out |= set(GROUPS)
    out |= {g for g in GROUPS if v.get(g)}
    return out


def stock():
    global _STOCK
    if _STOCK is None:
        with gzip.open(DATA_PATH, 'rt', encoding='utf-8') as f:
            _STOCK = json.load(f)
        for a in _STOCK['actors'].values():
            a.setdefault('ops', [])
    return _STOCK


def parse_files(files):
    actors, units, models, errors = {}, {}, {}, []
    effects = []
    for name in sorted(files):
        n = name.replace('\\', '/').lower()
        if not n.endswith('.xml'):
            continue
        if not (n.startswith('base.sc2data/gamedata/') or '/gamedata/' in n):
            continue
        try:
            root = ET.fromstring(files[name])
        except ET.ParseError as ex:
            errors.append(('FAIL', '%s %s: cannot read catalog: %s' % (RULE, name, ex)))
            continue
        for e in root:
            if not isinstance(e.tag, str):
                continue
            kind = target_kind(e.tag)
            wrapper = ET.Element('Catalog')
            wrapper.append(e)
            if kind == 'actor':
                add_entries(actors, wrapper)
            elif kind == 'unit':
                add_entries(units, wrapper)
            elif kind == 'model':
                add_entries(models, wrapper)
            elif e.tag.startswith('CEffectApplyBehavior'):
                for c in e.iter():
                    if c.tag == 'Behavior' and (c.get('value') or c.get('Link')):
                        effects.append((e.get('id') or e.tag, c.get('value') or c.get('Link')))
    return actors, units, models, effects, errors


def exceptions(notes):
    """Per-actor documented exceptions: equivalent stock display, or an intentional public alarm ring."""
    out, bad = {}, []
    for line in (notes or '').splitlines():
        line = re.sub(r'^\s*[-*]\s*', '', line).strip()
        if not line.startswith(('RANGE_INDICATOR_STOCK:', 'RANGE_INDICATOR_PUBLIC:')):
            continue
        if line in TEMPLATE_LINES:
            continue
        m = re.fullmatch(r'RANGE_INDICATOR_STOCK:\s*([\w.-]+)\s*\|\s*([\w.-]+)\s*::\s*(.+)', line)
        pub = re.fullmatch(r'RANGE_INDICATOR_PUBLIC:\s*([\w.-]+)\s*::\s*(.+)', line)
        if m:
            actor, kind, ref, reason = m.group(1), 'stock', m.group(2), m.group(3).strip()
        elif pub:
            actor, kind, ref, reason = pub.group(1), 'public', None, pub.group(2).strip()
        else:
            bad.append(line)
            continue
        if len(reason) < 10 or len(reason.split()) < 3 or (reason.startswith('<') and reason.endswith('>')):
            bad.append(line)
            continue
        if any(e[0] == kind for e in out.get(actor, [])):
            bad.append(line)
            continue
        out.setdefault(actor, []).append((kind, ref, reason))
    return out, bad


def galaxy_code(text):
    token = re.compile(r'"(?:\\.|[^"\\])*"|//[^\n]*|/\*.*?\*/', re.S)
    return token.sub(lambda m: m.group(0) if m.group(0).startswith('"') else re.sub(r'[^\n]', ' ', m.group(0)), text)


TEMPLATE_LINES = (
    'RANGE_INDICATOR_STOCK: <actor> | <stock indicator> :: <reason why this indicator matches the stock one> (GEN-RANGE-01)',
    'RANGE_INDICATOR_PUBLIC: <actor> :: <reason why every player must see this alarm ring> (GEN-RANGE-01)',
)


def placement_value(resolver, actors, unit, field, bindings=None):
    """Effective placement or placeholder actor of a unit actor."""
    value = None
    for x in resolver.chain(unit):
        if bindings is not None:
            if field in bindings.get(x, {}):
                value = bindings[x][field]
        else:
            for t, d in actors[x]['ops']:
                if t == field:
                    value = None if truth(d.get('removed')) else d.get('value')
    return value


def preserved_cursors(files, data, la, actors, base, res):
    """Custom copies of stock placement cursors or placeholders that replace the original for the same stock units.

    Only the unchanged stock indicator inherited by such a copy is allowed. Any other reference keeps the copy
    subject to the normal reuse check.
    """
    bindings = data.get('placement_bindings')
    if bindings is None:
        return set()
    candidates = {
        h for h in la
        if h not in data['actors'] and la[h].get('parent') in data['actors']
        and actors[h]['tag'] == data['actors'][la[h]['parent']]['tag']
    }
    if not candidates:
        return set()

    refs = {h: [] for h in candidates}
    for name, b in files.items():
        n = name.replace('\\', '/').lower()
        text = decode(b)
        if n.endswith('.xml'):
            try:
                root = ET.fromstring(b)
            except ET.ParseError:
                continue
            for entry in root:
                for node in entry.iter():
                    for attr, value in node.attrib.items():
                        for token in set(re.findall(r'[A-Za-z0-9_]+', value)) & candidates:
                            if node is entry and attr == 'id':
                                continue
                            refs[token].append((entry, node, attr))
                    if node.text and node.text.strip():
                        for token in set(re.findall(r'[A-Za-z0-9_]+', node.text)) & candidates:
                            refs[token].append((entry, node, '#text'))
        else:
            for token in set(re.findall(r'[A-Za-z0-9_]+', text)) & candidates:
                # A parent link is checked separately on the child actor.
                refs[token].append((None, None, name))

    children = {}
    for a_id, a in actors.items():
        if a.get('parent'):
            children.setdefault(a['parent'], []).append(a_id)

    allowed = set()
    for h in candidates:
        parent = la[h]['parent']
        if not refs[h] or lifecycle_excluded(res, h):
            continue
        ok = True
        for entry, node, attr in refs[h]:
            if entry is None:
                ok = False
                break
            field = node.tag
            unit = entry.get('id')
            if (field not in PLACEMENT_FIELDS or attr != 'value' or entry.tag != 'CActorUnit'
                    or unit not in data['actors']):
                ok = False
                break
            stack = [unit]
            seen = set()
            while stack and ok:
                u = stack.pop()
                if u in seen:
                    continue
                seen.add(u)
                stack.extend(children.get(u, []))
                current = placement_value(res, actors, u, field)
                if current != h:
                    if u == unit:
                        ok = False
                    continue
                if u not in data['actors'] or is_tumor(u):
                    ok = False
                    break
                original = placement_value(base, data['actors'], u, field, bindings)
                if original != parent:
                    ok = False
            if not ok:
                break
        if ok:
            allowed.add(h)
    return allowed


def lifecycle_excluded(res, h):
    return any(is_tumor(x) for x in res.chain(h))


def check_files(files, notes=''):
    try:
        return _check_files(files, notes)
    except Exception as ex:
        return [('FAIL', '%s checker could not run: %s: %s' % (RULE, type(ex).__name__, ex))]


def _check_files(files, notes=''):
    data = stock()
    la, lu, lm, effects, out = parse_files(files)
    base = Resolver(data['actors'], data['units'], data['models'])
    actors = copy.deepcopy(data['actors'])
    units = copy.deepcopy(data['units'])
    models = copy.deepcopy(data['models'])

    def overlay(dst, src):
        for k, a in src.items():
            if k not in dst:
                dst[k] = copy.deepcopy(a)
            else:
                if a.get('parent'):
                    dst[k]['parent'] = a['parent']
                dst[k]['ops'].extend(copy.deepcopy(a['ops']))
    overlay(actors, la)
    overlay(units, lu)
    overlay(models, lm)
    res = Resolver(actors, units, models)
    chain_cache, resolve_cache = {}, {}

    def cached_chain(k, original=res.chain):
        if k not in chain_cache:
            chain_cache[k] = original(k)
        return chain_cache[k]

    def cached_resolve(k, original=res.resolve):
        if k not in resolve_cache:
            resolve_cache[k] = original(k)
        return resolve_cache[k]

    res.chain = cached_chain
    res.resolve = cached_resolve
    exc, bad = exceptions(notes)
    for line in bad:
        out.append(('FAIL', '%s invalid or duplicate exception %r; use RANGE_INDICATOR_STOCK: <actor> | <stock indicator> :: <reason> or RANGE_INDICATOR_PUBLIC: <actor> :: <reason>, with a concrete reason of at least three words' % (RULE, line)))

    indicators = {k for k in actors if not k.startswith('@') and
                  ((k in data['indicators']) or (k in la and res.is_indicator(k)))}

    # External creations: actor messages and script calls.
    creators = {}
    for h in actors:
        if h.startswith('@'):
            continue
        # Only resolve actors that can contain creation messages.
        relevant = False
        for x in res.chain(h):
            for t, d in actors[x]['ops']:
                if t == 'On' and created_by(d) in indicators:
                    relevant = True
                    break
            if relevant:
                break
        if not relevant:
            continue
        for ev in res.resolve(h)['events']:
            target = created_by(ev)
            if target in indicators:
                creators.setdefault(target, []).append((h, local_event(ev.get('Terms')), ev.get('Terms', '')))
    lifecycle = Lifecycle(res, actors, data.get('placement_bindings'))

    script_uses = set()
    for name, b in files.items():
        n = name.replace('\\', '/').lower()
        if not n.endswith('.galaxy'):
            continue
        code = galaxy_code(decode(b))
        constants = {}
        for m in re.finditer(r'\b([A-Za-z_]\w*)\s*=\s*"([^"\n]*)"\s*;', code):
            constants.setdefault(m.group(1), set()).add(m.group(2))
        for m in re.finditer(r'\bActorCreate\w*\s*\(([^;]*)\)', code):
            arg = m.group(1)
            found = set(re.findall(r'"([^"\n]*)"', arg))
            for ident in re.findall(r'\b[A-Za-z_]\w*\b', re.sub(r'"(?:\\.|[^"\\])*"', '', arg)):
                found.update(constants.get(ident, ()))
            for v in found & indicators:
                script_uses.add(v)
        # Script-applied behaviors can activate stock or custom range actors.
        for m in re.finditer(r'\bUnitAddBehavior\s*\([^,\n;]+,\s*"([^"\n]+)"', code):
            effects.append((name + ' UnitAddBehavior', m.group(1)))

    # Custom units that inherit or receive a behavior which starts an existing indicator.
    def behavior_links(indicator):
        links = set()
        for ev in res.resolve(indicator)['events']:
            if ev.get('Send') == 'Create':
                m = re.match(r'Behavior\.([^.]+)\.On(?:\s*;|$)', ev.get('Terms', ''))
                if m:
                    links.add(m.group(1))
        return links

    used_by = {}
    stock_indicators = set(data['indicators'])
    links_cache = {k: behavior_links(k) for k in stock_indicators if k in actors}
    checked = set()

    def relevant_override(k):
        if k not in la:
            return False
        if any(t in RELEVANT for t, d in la[k]['ops']):
            return True
        return bool(la[k].get('parent'))

    for k in indicators:
        if k not in data['actors']:
            checked.add(k)
        elif any(relevant_override(x) for x in res.chain(k)):
            checked.add(k)

    # Custom actors reusing a stock indicator directly or through an inherited host.
    preserved = None
    for k, cs in creators.items():
        for h, local, terms in cs:
            if h in la and k in stock_indicators and h != k:
                direct = any(t == 'On' and created_by(d) == k for t, d in la[h]['ops'])
                inherited = h not in data['actors'] or bool(la[h].get('parent'))
                if not (direct or inherited):
                    continue
                if not direct and inherited:
                    if preserved is None:
                        preserved = preserved_cursors(files, data, la, actors, base, res)
                    if h in preserved:
                        parent = la[h]['parent']
                        original_events = [(e.get('Terms', ''), e.get('Target'), created_by(e))
                                           for e in base.resolve(parent)['events'] if created_by(e) == k]
                        current_events = [(e.get('Terms', ''), e.get('Target'), created_by(e))
                                          for e in res.resolve(h)['events'] if created_by(e) == k]
                        indicator_changed = any(relevant_override(x) for x in res.chain(k))
                        if (not indicator_changed and original_events == current_events
                                and any(t == terms for t, _, _ in original_events)):
                            continue
                # Local selection and targeting still must respect the minimap rule.
                target = res.resolve(k)
                if not local or target['RangeFlags'].get('Minimap') or target['minimap_icon']:
                    used_by.setdefault(k, []).append(h)

    for u in lu:
        chain = []
        cur = u
        while cur and cur in units and cur not in chain:
            chain.append(cur)
            cur = units[cur].get('parent')
        bs = set(b for b in unit_behaviors(chain, units) if b)
        old = set()
        if u in data['units']:
            och = []
            cur = u
            while cur and cur in data['units'] and cur not in och:
                och.append(cur)
                cur = data['units'][cur].get('parent')
            old = set(b for b in unit_behaviors(och, data['units']) if b)
        for k, links in links_cache.items():
            if (bs - old) & links:
                used_by.setdefault(k, []).append(u)
    for owner, beh in effects:
        for k, links in links_cache.items():
            if beh in links:
                used_by.setdefault(k, []).append(owner)

    checked.update(used_by)
    for k in script_uses:
        checked.add(k)

    for k in sorted(checked):
        st = res.resolve(k)
        ch = res.chain(k)
        problems = []
        missing = [actors[x].get('parent') for x in ch if actors[x].get('parent') and actors[x]['parent'] not in actors]
        if missing:
            problems.append('parent %s is unknown, so inherited visibility cannot be verified; use a known parent or define the parent actor' % missing[0])

        seen = viewers(st)
        minimap = bool(st['RangeFlags'].get('Minimap') or st['minimap_icon'])
        external_raw = [(h, terms) for h, local, terms in creators.get(k, [])]
        triggers = lifecycle.creations(k, external_raw)
        nonlocal_ = []
        placements = {}
        local_starts = []
        tumor_starts = []
        for h, terms, origins in triggers:
            label = terms if h == k else '%s: %s' % (h, terms)
            for kind, origin, exclusion in sorted(origins, key=str):
                if kind == 'local':
                    local_starts.append((origin, terms))
                elif kind == 'placement':
                    placements[origin] = label
                    if exclusion:
                        tumor_starts.append('%s (%s)' % (origin, exclusion))
                else:
                    nonlocal_.append(label if origin == '%s: %s' % (h, terms or 'unknown event') else '%s <- %s' % (label, origin))
        if k in script_uses:
            nonlocal_.append('Galaxy ActorCreate')
        for owner in used_by.get(k, []):
            nonlocal_.append('used by ' + owner)

        other = [g for g in GROUPS if g != 'Self' and g in seen]
        changes = []
        for x in ch:
            for t, d in actors[x]['ops']:
                if t == 'On' and (d.get('Send') or '').startswith(FILTER_MESSAGES):
                    changes.append(d.get('Send'))
        # Also detect another local actor changing this indicator's filters.
        for h in la:
            for t, d in la[h]['ops']:
                if h != k and t == 'On' and d.get('Target') == k and (d.get('Send') or '').startswith(FILTER_MESSAGES):
                    changes.append(d.get('Send'))

        temporary = bool(triggers) and not nonlocal_
        placement_only = temporary and bool(placements) and not local_starts
        nonlocal_ = list(dict.fromkeys(nonlocal_))
        if not temporary:
            why = ', '.join(nonlocal_) if nonlocal_ else 'no creation event'
            problems.append('always visible or lacks a temporary trigger (%s); show it only while its owner selects the structure or places a building' % why)
        if tumor_starts:
            problems.append('shown for creep tumor placement or a post-placement placeholder (%s); trigger it only from the placement cursor and exclude creep tumors' % ', '.join(dict.fromkeys(tumor_starts)))

        # Allies may see a structure's range only while placing a building.
        allowed = {'Ally'} if placement_only else set()
        leaking = [g for g in other if g not in allowed]
        if leaking:
            filters = 'Neutral and Enemy' if placement_only else 'Ally, Neutral and Enemy'
            problems.append('visible to %s; set Filter %s to 1' % (', '.join(leaking), filters))

        if temporary:
            ends = lifecycle.endings(k)
            missing_end = []
            for origin in placements:
                if ('placement', origin, lifecycle.placement(origin)[1]) not in ends and not any(
                        kind == 'placement' and end_host == origin for kind, end_host, _ in ends):
                    missing_end.append('end of placement on %s' % origin)
            local_ends = [o[1] for o in ends if o[0] == 'local']
            for start, terms in local_starts:
                m = re.fullmatch(r'SelectionLocalUpdate\.([^.]+)\.Start(?:EditorGround|EditorFlyer)?', start)
                if m:
                    ok_end = any(e in ('SelectionLocalUpdate.%s.Stop' % m.group(1), 'SelectionLocalUpdate.*.Stop') for e in local_ends)
                elif start.startswith(('Abil.', 'AbilHover.')):
                    ability = start.rsplit('.', 1)[0]
                    ok_end = any(e.rsplit('.', 1)[0] == ability for e in local_ends)
                else:
                    # Morph while selected: the matching selection stop or another local end removes it.
                    ok_end = bool(local_ends)
                if not ok_end:
                    missing_end.append('end of %s' % start)
            if missing_end:
                problems.append('not removed after %s; destroy the indicator when deselected or when placement ends or is cancelled' % ', '.join(dict.fromkeys(missing_end)))
        if changes:
            problems.append('actor events change its player filters (%s); remove dynamic filter changes or keep the indicator owner-only' % ', '.join(dict.fromkeys(changes)))
        if minimap:
            problems.append('shown on the minimap; set RangeFlags Minimap to 0 and remove any MinimapIcon')

        for kind, ref, reason in exc.get(k, []):
            remaining = []
            if kind == 'public':
                for p in problems:
                    if not p.startswith(('visible to ', 'always visible or lacks a temporary trigger')):
                        remaining.append(p)
                label = 'is a documented public alarm ring'
            elif ref not in data['indicators']:
                problems.append('exception names %s, which is not a stock range indicator' % ref)
                continue
            else:
                rs = base.resolve(ref)
                rv = viewers(rs)
                for p in problems:
                    if p.startswith('visible to ') and set(leaking) <= rv:
                        continue
                    if p.startswith('always visible or lacks a temporary trigger') and ref in PUBLIC_RADARS:
                        continue
                    if p.startswith('shown on the minimap') and ref in PUBLIC_RADARS and rs['RangeFlags'].get('Minimap'):
                        continue
                    remaining.append(p)
                label = 'follows stock %s' % ref
            if len(remaining) < len(problems):
                out.append(('PASS', '%s %s %s: %s' % (RULE, k, label, reason)))
            elif problems:
                remaining.append('exception %s does not permit this display' % (ref or 'RANGE_INDICATOR_PUBLIC'))
            problems = remaining
        for p in problems:
            prefix = '%s %s' % (RULE, k)
            if k in used_by:
                prefix += ' (used by %s)' % ', '.join(dict.fromkeys(used_by[k]))
            out.append(('FAIL', '%s: %s; for an intentional exception document RANGE_INDICATOR_STOCK: %s | <stock indicator> :: <reason> or, for a public alarm ring off the minimap, RANGE_INDICATOR_PUBLIC: %s :: <reason> in Design_Note.md' % (prefix, p, k, k)))

    for k in sorted(set(exc) - indicators):
        out.append(('FAIL', '%s exception names %s, which is not a range indicator in this build; correct the actor id or remove the exception' % (RULE, k)))

    if not any(s == 'FAIL' for s, _ in out):
        out.append(('PASS', '%s %d custom or reused range indicator(s) checked' % (RULE, len(checked))))
    return out


def notes_for(path, files):
    import checks_command_cards as CCC
    return CCC.notes_for(path, files)


def check_map(c):
    return check_files(c.files, notes_for(c.path, c.files))


def main():
    import argparse
    from sc2forge import reader
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('path')
    a = ap.parse_args()
    m = reader.read_map(a.path)
    rows = check_files(m.files, notes_for(a.path, m.files))
    for s, msg in rows:
        print('%s %s' % (s, msg))
    sys.exit(1 if any(s == 'FAIL' for s, _ in rows) else 0)


if __name__ == '__main__':
    main()
