#!/usr/bin/env python3
"""Check attach methods, burrow and morph return buttons, and attached parts on imported body meshes.

  python3 tools/checks/checks_attachment_return.py <map.SC2Map | mod.SC2Mod | folder>
Static only; a pass does not prove the behaviour in game.
"""
import copy, functools, gzip, json, os, re, sys, tempfile
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path[:0] = [p for p in (HERE, TOOLS, os.path.join(TOOLS, 'lib'), os.path.join(TOOLS, 'sc2model')) if p not in sys.path]
import scan_command_cards as SC

R_ATTACH = 'GEN-COMPOSE-12'
R_RETURN = 'GEN-MORPH-06'
R_MESH = 'GEN-COMPOSE-13'
MAX_DISTANCE = 0.15   # model units between an attached part's host point and the host body surface
RULES = (R_ATTACH, R_RETURN, R_MESH)


@functools.lru_cache(maxsize=1)
def reference():
    with gzip.open(os.path.join(HERE, 'data', 'stock_attachment_morph.json.gz'), 'rt', encoding='utf-8') as f:
        d = json.load(f)
    with gzip.open(os.path.join(HERE, 'data', 'stock_command_cards.json.gz'), 'rt', encoding='utf-8') as f:
        d['stacks'] = json.load(f)['stacks']
    with open(os.path.join(TOOLS, 'lib', 'sc2forge', 'data', 'card_positions.json'), encoding='utf-8') as f:
        d['positions'] = json.load(f).get('base', {})
    d['keyword_set'] = set(d['keywords'])
    return d


def norm(n):
    return (n or '').replace(chr(92), '/').lower()


def family(tag):
    for p in ('CUnit', 'CAbil', 'CModel', 'CActor', 'CAttachMethod'):
        if tag.startswith(p):
            return p
    return tag


class Catalog:
    def __init__(self, files):
        self.entries = []
        self.by = {}
        self.errors = []
        for n in sorted(files):
            low = norm(n)
            if low.startswith('base.sc2data/gamedata/') and low.endswith('.xml'):
                try:
                    b = files[n]
                    root = ET.fromstring(b)
                except ET.ParseError as e:
                    self.errors.append('%s: cannot parse GameData: %s' % (n, e))
                    continue
                for e in root:
                    if isinstance(e.tag, str) and e.get('id'):
                        self.entries.append((n, e))
                        self.by.setdefault((family(e.tag), e.get('id')), []).append(e)

    def get(self, fam, i):
        return self.by.get((fam, i), [])

    def chain(self, fam, i):
        """Entry definitions, most specific first, followed by parents."""
        out, seen = [], set()
        todo = [i]
        while todo:
            k = todo.pop(0)
            if not k or k in seen:
                continue
            seen.add(k)
            es = self.get(fam, k)
            out.extend(reversed(es))
            for e in es:
                if e.get('parent'):
                    todo.append(e.get('parent'))
            if not es and k != i:
                out.append(ET.Element('Inherited', id=k))
        return out

    def inherited(self, fam, i, tag):
        for e in self.chain(fam, i):
            c = e.find(tag)
            if c is not None:
                return c
        return None


def exemptions(notes, kind):
    out = {}
    for m in re.finditer(r'^[ \t]*(?:[-*][ \t]+)?%s:[ \t]*(\S+)[ \t]*::[ \t]*(\S.*?)[ \t]*$' % kind, notes or '', re.M):
        if m.group(1) != '*' and len(m.group(2).split()) >= 2:
            out[m.group(1)] = m.group(2)
    return out


def attachment_tokens(name):
    """Ref_Weapon Left 01 -> {'Weapon': 1, 'Left': 1}; a numeric suffix indexes every preceding part."""
    s = name[4:] if name.lower().startswith('ref_') else name
    parts = s.split()
    idx = 0
    if len(parts) > 1 and parts[-1].isdigit():
        idx = int(parts.pop())
    return {p.lower(): idx for p in parts}


def parse_query(value, methods, keywords):
    """Return (custom/stock method ids and direct points, unknown tokens). Direct points may carry a numeric index."""
    toks = (value or '').split()
    out, bad = [], []
    i = 0
    while i < len(toks):
        t = toks[i]
        i += 1
        if t in methods:
            out.append(('method', t, None))
        elif t.startswith('$') or t == 'IGNORE':
            out.append(('template', t, None))
        elif t in keywords:
            idx = None
            if i < len(toks) and toks[i].isdigit():
                idx = int(toks[i]); i += 1
            out.append(('point', t, idx))
        elif t.startswith('Ref_'):
            out.append(('ref', t, None))
        else:
            bad.append(t)
    return out, bad

class Checker:
    def __init__(self, files, notes=''):
        self.files = {norm(n): b for n, b in files.items()}
        self.cat = Catalog(files)
        self.notes = notes
        self.ref = reference()
        self.rows = {r: [] for r in RULES}
        self.filters = dict(self.ref['filters'])
        self.methods = set(self.ref['methods'])
        self.keywords = set(self.ref['keywords'])
        for (_, _), es in self.cat.by.items():
            for e in es:
                if e.tag.startswith('CAttachMethod'):
                    i = e.get('id')
                    self.methods.add(i)
                    if e.tag == 'CAttachMethodFilter' and e.find('Logic') is None and e.find('AttachType') is None:
                        ks = []
                        for c in e.findall('Keys'):
                            if c.get('Keyword'):
                                k = {'keyword': c.get('Keyword')}
                                if c.get('Index') is not None:
                                    k['index'] = int(c.get('Index'))
                                ks.append(k)
                        if ks:
                            self.filters[i] = ks
                        else:
                            self.filters.pop(i, None)
                    elif e.find('Logic') is not None or e.find('AttachType') is not None:
                        self.filters.pop(i, None)
        for es in self.cat.by.values():
            for e in es:
                if e.tag.startswith('CAttachMethod'):
                    for c in e.findall('Keys'):
                        if c.get('Keyword'):
                            self.keywords.add(c.get('Keyword'))
        self.tmp = tempfile.TemporaryDirectory(prefix='attachment_return_')
        self.models = {}
        self.mesh_exempt = exemptions(notes, 'ATTACHED_PART_OFFSET')
        self.creators = {}
        for n, e in self.cat.entries:
            if e.tag.startswith('CActor'):
                for c in e.findall('On'):
                    words = (c.get('Send') or '').split()
                    if len(words) >= 2 and words[0] == 'Create':
                        self.creators.setdefault(words[1], []).append(e.get('id'))
                    elif words and words[0] == 'Create':
                        pass
                # Self-creation: <On Terms="ActorCreation" ...> is not a host.
                for c in e.findall('On'):
                    terms = c.get('Terms') or ''
                    if terms.startswith('ActorCreation.') and (c.get('Send') or '').strip() == 'Create':
                        self.creators.setdefault(e.get('id'), []).append(terms.split('.', 1)[1].split()[0])

    def fail(self, rule, msg):
        row = ('FAIL', rule + ' ' + msg)
        if row not in self.rows[rule]:
            self.rows[rule].append(row)

    def model_path(self, actor):
        m = self.cat.inherited('CActor', actor, 'Model')
        if m is None or not m.get('value'):
            return None
        p = self.cat.inherited('CModel', m.get('value'), 'Model')
        if p is None or not p.get('value'):
            return None
        key = norm(p.get('value'))
        return key if key in self.files and key.endswith('.m3') else None

    def hosts(self, actor, seen=()):
        """Unit actors that create this actor, directly or through other attachments."""
        if actor in seen:
            return set()
        out = set()
        tags = [e.tag for e in self.cat.get('CActor', actor)]
        if 'CActorUnit' in tags:
            return {actor}
        for h in self.creators.get(actor, []):
            out |= self.hosts(h, seen + (actor,))
        return out

    def weapons(self):
        """Launch effect -> units carrying a weapon that fires it."""
        effects = {}
        for (f, i), es in self.cat.by.items():
            if f == 'CAttachMethod':
                continue
        # Effect ids are not a stored family; use all entries.
        allx = {}
        for n, e in self.cat.entries:
            if e.tag.startswith('CEffect'):
                allx.setdefault(e.get('id'), []).append(e)
            elif e.tag.startswith('CWeapon'):
                pass
        wp = {}
        for n, e in self.cat.entries:
            if e.tag.startswith('CWeapon'):
                c = e.find('Effect')
                if c is not None:
                    found, stack = set(), [c.get('value')]
                    while stack:
                        x = stack.pop()
                        if not x or x in found:
                            continue
                        found.add(x)
                        for ef in allx.get(x, []):
                            for ch in ef:
                                if ch.tag == 'EffectArray' and ch.get('value'):
                                    stack.append(ch.get('value'))
                    for x in found:
                        wp.setdefault(x, set()).add(e.get('id'))
        return wp

    def action_hosts(self, actor, weapon_map):
        e = self.cat.get('CActor', actor)
        launches = {x.get('effectLaunch') for x in e if x.get('effectLaunch')}
        ws = set()
        for l in launches:
            ws |= weapon_map.get(l, set())
        units = set()
        for n, u in self.cat.entries:
            if u.tag == 'CUnit':
                if any(w.get('Link') in ws for w in u.findall('WeaponArray')):
                    units.add(u.get('id'))
        out = set()
        for n, a in self.cat.entries:
            if a.tag == 'CActorUnit' and (a.get('unitName') or a.get('id')) in units:
                out.add(a.get('id'))
        return out

    def model(self, path):
        if path not in self.models:
            import m3common as C
            studio = C.find_m3studio()
            if not studio:
                self.models[path] = None
            else:
                from unit_pose_check import Poses
                io = C.load_io_m3()
                fp = os.path.join(self.tmp.name, 'model_%d.m3' % len(self.models))
                with open(fp, 'wb') as f:
                    f.write(self.files[path])
                poses = Poses(io, fp)
                m = poses.mesh
                m.attachment_poses = poses
                atts = {C.text(a.name, m.sl): a.bone for a in m.sl[m.m.attachment_points]}
                self.models[path] = (m, atts)
        return self.models[path]

    def resolve(self, value, atts):
        """Attachment point names selected by a query, or None if the query does not select by name."""
        parsed, bad = parse_query(value, self.methods, self.keywords)
        selected = None
        for kind, t, idx in parsed:
            if kind == 'method' and t in self.filters:
                keys = self.filters[t]
            elif kind == 'point' and t != 'IGNORE':
                keys = [{'keyword': t}] if idx is None else [{'keyword': t, 'index': idx}]
            elif kind == 'ref':
                selected = {n for n in atts if n.lower() == t.lower()} if selected is None else selected & {n for n in atts if n.lower() == t.lower()}
                continue
            else:
                continue
            hit = set()
            for n in atts:
                tk = attachment_tokens(n)
                if all(k['keyword'].lower() in tk and ('index' not in k or tk[k['keyword'].lower()] == k['index']) for k in keys):
                    hit.add(n)
            selected = hit if selected is None else selected & hit
        return selected

    def site_query(self, op):
        q = self.cat.inherited('CActor', op, 'AttachQuery')
        if q is not None:
            return q.get('Methods', '')
        return self.ref['sites'].get(op)

    def attachments(self):
        cat = self.cat
        weapon_map = self.weapons()
        count = 0
        for n, e in cat.entries:
            i = e.get('id')
            for q in e.iter():
                if not isinstance(q.tag, str) or 'Methods' not in q.attrib:
                    continue
                if not (q.tag.endswith('AttachQuery') or q.tag == 'AttachQuery'):
                    continue
                count += 1
                value = q.get('Methods', '')
                parsed, bad = parse_query(value, self.methods, self.keywords)
                known_refs = None
                for t in list(bad):
                    pass
                hosts = set()
                if e.tag.startswith('CActor'):
                    if q.tag == 'LaunchAttachQuery':
                        hosts = self.action_hosts(i, weapon_map)
                    elif e.tag == 'CActorUnit':
                        hosts = {i}
                paths = {p for p in (self.model_path(h) for h in hosts) if p}
                if bad:
                    ref_ok = set()
                    # A literal model attachment point name is valid when an imported model has it.
                    candidates = paths or {p for p in self.files if p.endswith('.m3')}
                    if paths:
                        for p in paths:
                            md = self.model(p)
                            if md:
                                ref_ok |= {a[4:] if a.startswith('Ref_') else a for a in md[1]}
                    bad = [t for t in bad if t not in ref_ok]
                for t in bad:
                    self.fail(R_ATTACH, '%s %s: %s Methods="%s" uses unknown attach method or point "%s"; use a defined CAttachMethod* id or an existing model attachment point (for example AMFilterWeaponLeft)' % (n, i, q.tag, value, t))
                if q.tag == 'LaunchAttachQuery':
                    self.check_points(n, i, value, paths, None)
            for hs in list(e.findall('HostSiteOps')):
                for op in (hs.get('Ops') or '').split():
                    value = self.site_query(op)
                    if value is None:
                        continue
                    hosts = self.hosts(i)
                    paths = {p for p in (self.model_path(h) for h in hosts) if p}
                    addition = any((x.get('parent') or '') == 'ModelAddition' for x in cat.chain('CActor', i)) or e.get('parent') == 'ModelAddition'
                    self.check_points(n, i, value, paths, i if addition else None)
        return count

    def check_points(self, n, i, value, paths, part):
        for p in sorted(paths):
            try:
                md = self.model(p)
                if md is None:
                    self.rows[R_ATTACH].append(('WARN', '%s %s: imported model %s not checked; install m3studio or set M3STUDIO_DIR and rerun' % (R_ATTACH, i, p)))
                    continue
                m, atts = md
                pts = self.resolve(value, atts)
                if pts is None:
                    continue
                if not pts:
                    self.fail(R_ATTACH, '%s %s: attach query "%s" matches no attachment point of %s; add the point to the model or correct the query' % (n, i, value, p))
                    continue
                if part:
                    for a in sorted(pts):
                        d, limit = self.distance(m, p, atts[a])
                        if d > limit:
                            if part in self.mesh_exempt:
                                self.rows[R_MESH].append(('PASS', '%s %s: documented offset %.3f at %s (%s)' % (R_MESH, part, d, a, self.mesh_exempt[part])))
                            else:
                                self.fail(R_MESH, '%s %s: %s on %s is %.3f from the body mesh (limit %.3f); move the attachment onto the body and parent it to the body bone' % (n, part, a, p, d, limit))
                        else:
                            self.mesh_ok = getattr(self, 'mesh_ok', []) + [(part, a, d)]
            except Exception as ex:
                self.fail(R_MESH if part else R_ATTACH, '%s %s: cannot read model %s: %s' % (n, i, p, ex))

    def distance(self, m, p, bone):
        import numpy as np
        cache = getattr(self, '_poses', {})
        self._poses = cache
        if p not in cache:
            from unit_pose_check import rest_worlds
            poses = m.attachment_poses
            si = m.find_sequence('Stand')
            if si is not None:
                w = poses.world(si, 0.0)
                pos = poses.skin(w)
            else:
                w = rest_worlds(poses)
                pos = poses.skin(w)
            faces = []
            for dv in m.sl[m.m.divisions][:1]:
                faces = np.array(list(m.sl[dv.faces]), dtype=np.int64).reshape(-1, 3)
            cache[p] = (w, pos, faces)
        w, pos, faces = cache[p]
        x = np.asarray(w[bone])[3, :3]
        size = float(np.max(pos.max(axis=0) - pos.min(axis=0))) if len(pos) else 0.0
        limit = max(MAX_DISTANCE, 0.05 * size)
        return surface_distance(x, pos, faces), limit

    def returns(self):
        cat, ref = self.cat, self.ref
        morph = {k: dict(v) for k, v in ref['morphs'].items()}
        custom_abil = []
        for n, e in cat.entries:
            if e.tag.startswith('CAbilMorph'):
                custom_abil.append(e)
        # Resolve parents in dependency order.
        pending = list(custom_abil)
        initialized = set()
        for _ in range(len(pending) + 1):
            rest = []
            for e in pending:
                i, parent = e.get('id'), e.get('parent')
                if parent and i not in morph and parent not in morph and any(x.get('id') == parent for x in pending if x is not e):
                    rest.append(e)
                    continue
                if i not in initialized:
                    if i in morph and not parent:
                        morph[i] = dict(morph[i])
                    else:
                        morph[i] = dict(morph.get(parent, morph.get(i, {})))
                    initialized.add(i)
                for c in e.findall('InfoArray'):
                    k = c.get('index') or '0'
                    if c.get('removed') == '1':
                        morph[i].pop(k, None)
                    elif c.get('Unit') is not None:
                        morph[i][k] = c.get('Unit')
            if not rest or len(rest) == len(pending):
                break
            pending = rest

        doc = self.files.get('documentinfo', b'')
        doc = doc.decode('utf-8', 'replace') if isinstance(doc, bytes) else str(doc)
        stack = 'liberty_campaign' if 'LibertyCampaign' in doc and 'liberty_campaign' in ref['stacks'] else 'multiplayer'
        stock = ref['stacks'].get(stack, ref['stacks']['multiplayer'])['units']

        cache = {}
        def unit(u, seen=()):
            if u in cache:
                return cache[u]
            if u in seen:
                raise ValueError('cyclic unit inheritance at %s' % u)
            own = u in initialized_units
            es = cat.get('CUnit', u)
            if not es:
                s = stock.get(u) or {}
                d = dict(cards=copy.deepcopy(s.get('cards') or []), abil=list(s.get('abils') or []), known=u in stock)
                cache[u] = d
                return d
            d = None
            for j, e in enumerate(es):
                if d is None:
                    if e.get('parent'):
                        d = copy.deepcopy(unit(e.get('parent'), seen + (u,)))
                    elif u in stock:
                        s = stock[u]
                        d = dict(cards=copy.deepcopy(s.get('cards') or []), abil=list(s.get('abils') or []), known=True)
                    else:
                        d = dict(cards=[], abil=[], known=True)
                before = [list(c) for c in d['cards']]
                snapshot = [[copy.deepcopy(b) for b in c] for c in d['cards']]
                SC.merge_cards(d['cards'], e)
                SC.merge_abilities(d['abil'], e)
                # Mark appended buttons, including appended buttons on a newly added card.
                offset = 0
                for cl in e.findall('CardLayouts'):
                    ci = cl.get('index')
                    if ci is None:
                        ci = None
                self.mark_appended(d, snapshot, e, u)
            cache[u] = d
            return d

        initialized_units = set()
        checked = 0
        for n, e in cat.entries:
            if e.tag != 'CUnit':
                continue
        seen_units = set()
        for n, e in cat.entries:
            if e.tag != 'CUnit' or e.get('id') in seen_units:
                continue
            u = e.get('id')
            seen_units.add(u)
            if u in stock and not any(x.get('parent') for x in cat.get('CUnit', u)):
                continue   # overrides of stock units keep Blizzard's own shared cards unless derived units are made
            d = unit(u)
            if not d['known']:
                continue
            abil = {a for a in d['abil'] if a}
            removed = set()
            parent = next((x.get('parent') for x in cat.get('CUnit', u) if x.get('parent')), None)
            if parent:
                pd = unit(parent)
                removed = {a for a in pd['abil'] if a} - abil
            else:
                pd = dict(cards=[], abil=[])
            targets = {}
            for a in abil:
                for t in set(morph.get(a, {}).values()):
                    if t and t != u:
                        targets.setdefault(t, set()).add(a)

            def reverse(t):
                td = unit(t)
                return any(u in morph.get(a, {}).values() for a in td['abil'] if a)

            # A removed inherited reversible morph must have a replacement for the new unit.
            dead_return = {}
            for a in removed:
                if a in morph and morph[a]:
                    dead_return[a] = set(morph[a].values())

            for ci, card in enumerate(d['cards']):
                def cell(b):
                    fp = ref['positions'].get(b.get('Face')) or [0, 0]
                    try:
                        return (int(b.get('Row', fp[0])), int(b.get('Column', fp[1])))
                    except (TypeError, ValueError):
                        return None

                def cmd(b):
                    return (b.get('AbilCmd') or '').split(',')[0]

                live = [(j, b) for j, b in enumerate(card) if b and b.get('Type', 'AbilCmd') != 'Undefined'
                        and any(b.get(k) for k in ('Face', 'AbilCmd', 'Type'))]

                # Stock cards contain later shared multi-selection copies. The first occurrence of each
                # inherited morph command is the form's own button.
                pcards = pd['cards'][ci] if ci < len(pd['cards']) else []
                primary = {}
                for pj, pb in enumerate(pcards):
                    if pb and cmd(pb) and cmd(pb) not in primary:
                        primary[cmd(pb)] = pj

                def secondary(j, b):
                    orig = pcards[j] if j < len(pcards) else None
                    a = cmd(b)
                    if not a or orig is None or cmd(orig) != a or b.get('_appended'):
                        return False
                    return a in morph and primary.get(a) != j

                # If the custom button rebound a later slot, the later slot is custom; keep it.
                live = [(j, b) for j, b in live if not secondary(j, b)]

                # Only reversible morphs of the parent are relevant as inherited return commands.
                parent_return = set()
                for da, ts in dead_return.items():
                    for t0 in ts:
                        if any(parent in morph.get(x, {}).values() for x in unit(t0)['abil'] if x):
                            parent_return.add(da)
                burrowed = bool(parent and 'burrowed' in parent.lower())
                if burrowed:
                    for da in dead_return:
                        if da in parent_return or 'up' in da.lower() or 'burrow' in da.lower():
                            parent_return.add(da)

                dead = [(j, b) for j, b in live if cmd(b) in parent_return]
                for j, b in live:
                    a = cmd(b)
                    if a and a not in abil and a not in dead_return and a in morph:
                        if any(c.get('id') == a for _, c in cat.entries if c.tag.startswith('CAbilMorph')):
                            self.fail(R_RETURN, '%s %s card %d: index %d points to custom morph %s, which is not on the unit; restore the ability or remove the button' % (n, u, ci, j, a))
                for t, aa in targets.items():
                    if not reverse(t):
                        continue
                    checked += 1
                    own = [(j, b) for j, b in live if cmd(b) in aa]
                    valid = [(j, b) for j, b in own if (b.get('AbilCmd') or '').split(',')[-1] in ('Execute', '0')
                             or re.fullmatch(r'Morph\d+', (b.get('AbilCmd') or '').split(',')[-1] or '')]
                    where = '%s %s card %d' % (n, u, ci)
                    if len(own) != 1 or len(valid) != 1:
                        if ci == 0 or own:
                            self.fail(R_RETURN, '%s: %d button(s) for the reversible morph to %s (%s); need exactly one working button bound to an ability on the unit' % (where, len(own), t, ', '.join(sorted(aa))))
                    for j, b in own:
                        bc = cell(b)
                        for k, other in live:
                            if k == j or bc is None or cell(other) != bc:
                                continue
                            oc = cmd(other)
                            orig = pcards[k] if k < len(pcards) else None
                            inherited_unchanged = orig is not None and {x: y for x, y in orig.items()} == {x: y for x, y in other.items()}
                            if inherited_unchanged and not b.get('_appended'):
                                # Ignore overlaps that Blizzard already uses for conditional shared buttons.
                                bj = pcards[j] if j < len(pcards) else None
                                if bj is not None and cell(bj) == bc and oc not in parent_return:
                                    continue
                            conflict = ((oc and oc in abil) or (not oc and other.get('Face'))
                                        or oc in parent_return or other.get('_appended'))
                            if conflict:
                                if b.get('Requirements') and other.get('Requirements') and b.get('Requirements') != other.get('Requirements'):
                                    continue
                                self.fail(R_RETURN, '%s: morph button %s at index %d shares row %d column %d with index %d (%s); rebind the inherited button by index instead of appending another' % (
                                    where, b.get('AbilCmd'), j, bc[0], bc[1], k, other.get('AbilCmd') or other.get('Face')))
                        if b.get('_appended') == u:
                            for pj, pb in enumerate(pcards):
                                if pb and cmd(pb) in parent_return:
                                    self.fail(R_RETURN, '%s: morph button %s was appended, but inherited index %d held the replaced morph %s; rebind that index' % (
                                        where, b.get('AbilCmd'), pj, cmd(pb)))
                                    break
                if dead and ci == 0:
                    reversible_changed = any(reverse(t) for t in targets)
                    # An unburrowed unit may deliberately lose its burrow ability altogether.
                    if reversible_changed or burrowed:
                        for j, b in dead:
                            self.fail(R_RETURN, '%s %s card %d: index %d still points to removed inherited morph %s; rebind this button to the replacement morph' % (n, u, ci, j, cmd(b)))
                        if not reversible_changed:
                            self.fail(R_RETURN, '%s %s: the inherited return morph was removed and no working reversible return morph replaced it' % (n, u))
            if not d['cards']:
                for t in targets:
                    if reverse(t):
                        self.fail(R_RETURN, '%s %s: reversible morph to %s has no command card' % (n, u, t))
        return checked

    def mark_appended(self, d, before, e, u):
        cards = copy.deepcopy(before)
        for cl in e.findall('CardLayouts'):
            ci = cl.get('index')
            if ci is None:
                cards.append([])
                idx = len(cards) - 1
            else:
                idx = int(ci)
                while len(cards) <= idx:
                    cards.append([])
            if cl.get('removed') == '1':
                cards[idx] = []
                continue
            for b in cl.findall('LayoutButtons'):
                bi = b.get('index')
                if bi is None:
                    cards[idx].append({})
                    j = len(cards[idx]) - 1
                    if idx < len(d['cards']) and j < len(d['cards'][idx]) and d['cards'][idx][j] is not None:
                        d['cards'][idx][j]['_appended'] = u
                else:
                    j = int(bi)
                    while len(cards[idx]) <= j:
                        cards[idx].append(None)


def reverse_parent(x):
    return bool(x)


def surface_distance(x, pos, faces):
    """Exact distance from point x to the triangle surface."""
    import numpy as np
    if len(pos) == 0:
        return float('inf')
    vd = np.linalg.norm(pos - x, axis=1)
    best = float(vd.min())
    if len(faces) == 0:
        return best
    tri = pos[faces]
    lo = tri.min(axis=1)
    hi = tri.max(axis=1)
    gap = np.maximum(np.maximum(lo - x, x - hi), 0)
    cand = np.linalg.norm(gap, axis=1) <= best
    tri = tri[cand]
    if not len(tri):
        return best
    a, b, c = tri[:, 0], tri[:, 1], tri[:, 2]
    ab, ac = b - a, c - a
    nrm = np.cross(ab, ac)
    nn = np.einsum('ij,ij->i', nrm, nrm)
    ap = x - a
    d00 = np.einsum('ij,ij->i', ab, ab)
    d01 = np.einsum('ij,ij->i', ab, ac)
    d11 = np.einsum('ij,ij->i', ac, ac)
    d20 = np.einsum('ij,ij->i', ap, ab)
    d21 = np.einsum('ij,ij->i', ap, ac)
    den = d00 * d11 - d01 * d01
    ok = (den > 1e-20) & (nn > 1e-20)
    safe = np.where(ok, den, 1.0)
    v = (d11 * d20 - d01 * d21) / safe
    w = (d00 * d21 - d01 * d20) / safe
    inside = ok & (v >= 0) & (w >= 0) & (v + w <= 1)
    proj = a + v[:, None] * ab + w[:, None] * ac
    if inside.any():
        best = min(best, float(np.linalg.norm(proj[inside] - x, axis=1).min()))
    for p, q in ((a, b), (b, c), (c, a)):
        edge = q - p
        ll = np.einsum('ij,ij->i', edge, edge)
        t = np.clip(np.einsum('ij,ij->i', x - p, edge) / np.where(ll > 0, ll, 1), 0, 1)
        dd = np.linalg.norm(p + t[:, None] * edge - x, axis=1)
        best = min(best, float(dd.min()))
    return best


def check_files(files, notes='', only=None):
    rows = []
    ch = None
    try:
        ch = Checker(files, notes)
        for err in ch.cat.errors:
            for r in RULES:
                ch.fail(r, err)
        counts = {}
        for group, fn in ((('attach',), ch.attachments), (('return',), ch.returns)):
            try:
                counts[group[0]] = fn()
            except Exception as ex:
                for r in ((R_ATTACH, R_MESH) if group[0] == 'attach' else (R_RETURN,)):
                    ch.fail(r, 'check could not run: %s: %s' % (type(ex).__name__, ex))
        labels = {
            R_ATTACH: '%d attach queries checked' % counts.get('attach', 0),
            R_RETURN: '%d reversible morph card commands checked' % counts.get('return', 0),
            R_MESH: '%d attached parts measured on imported body meshes' % len(getattr(ch, 'mesh_ok', [])),
        }
        for r in RULES:
            if only and r != only:
                continue
            rows += ch.rows[r] or [('PASS', '%s %s' % (r, labels[r]))]
    except Exception as ex:
        for r in RULES:
            if not only or r == only:
                rows.append(('FAIL', '%s check could not run: %s: %s' % (r, type(ex).__name__, ex)))
    finally:
        if ch is not None:
            ch.tmp.cleanup()
    return list(dict.fromkeys(rows))


def mod_findings(files, path):
    import checks_command_cards as CCC
    return check_files(files, CCC.notes_for(path, files))


def check_map(c, only=None):
    import checks_command_cards as CCC
    return check_files(c.files, CCC.notes_for(c.path, c.files), only)


def main():
    from sc2forge import reader
    path = sys.argv[1]
    files = reader.read_folder(path) if os.path.isdir(path) else reader.read_archive(path)
    rows = mod_findings(files, path)
    for s, m in rows:
        print(s, m)
    return 1 if any(s == 'FAIL' for s, _ in rows) else 0


if __name__ == '__main__':
    sys.exit(main())
