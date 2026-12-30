#!/usr/bin/env python3
"""GEN-PROD-01: custom units are producible through their producers' command cards; replaced stock units are not.

  python3 tools/checks/checks_producible.py <map.SC2Map|mod.SC2Mod|component folder> [--unit-test <UnitTest map>]

For each custom unit or building the check follows producer button -> ability command -> ability info slot -> produced
unit, using the merged stock multiplayer command cards and ability info plus the map's own GameData. Per-player
availability comes from StarSkillForge/command_cards.json (hidden_units) and from TechTreeUnitAllow(..., false) locks in
the map script. Burrowed forms, cocoons, eggs, missiles and units with a PRODUCE_OK note are exempt.
With --unit-test (or when the input is a unit test map) it also checks that the unit test produces each custom unit
through a real production command instead of only creating it with UnitCreate.
Static only: it does not prove what the game shows or accepts. Exit codes: 0 pass, 1 failure, 2 unreadable input.
"""
import copy, functools, gzip, json, os, re, sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path[:0] = [p for p in (HERE, TOOLS, os.path.join(TOOLS, 'lib')) if p not in sys.path]

RULE = 'GEN-PROD-01'
CARDS = os.path.join(HERE, 'data', 'stock_command_cards.json.gz')
INFO = os.path.join(HERE, 'data', 'stock_morph_unlocks.json.gz')
IDS = os.path.join(TOOLS, 'lib', 'sc2forge', 'data', 'sc2_ids.json')
EMBEDDED = ('StarSkillForge/command_cards.json', 'VibeStarForge/command_cards.json')
PROD_CLASSES = ('CAbilTrain', 'CAbilWarpTrain', 'CAbilBuild', 'CAbilMorph', 'CAbilMorphPlacement')
EXEMPT_RE = re.compile(r'(Burrowed|Cocoon|Egg|Missile|Dummy)$')
NOTE_RE = re.compile(r'PRODUCE_OK:[ \t]*([A-Za-z0-9_]+)[ \t]*::[ \t]*\S')


def norm(files):
    return {k.replace('\\', '/'): v for k, v in files.items()}


def decode(b):
    return b.decode('utf-8-sig', 'replace') if isinstance(b, (bytes, bytearray)) else str(b)


@functools.lru_cache(maxsize=1)
def stock_cards():
    with gzip.open(CARDS, 'rt', encoding='utf-8') as f:
        return json.load(f)['stacks']['multiplayer']['units']


@functools.lru_cache(maxsize=1)
def stock_abils():
    with gzip.open(INFO, 'rt', encoding='utf-8') as f:
        return json.load(f)['stacks']['multiplayer']['abil']


@functools.lru_cache(maxsize=1)
def stock_units():
    with open(IDS, encoding='utf-8') as f:
        return set(json.load(f)['units'])


def gamedata(files, name):
    """All catalog entries of one kind across every GameData XML file; custom catalogs may share one file."""
    prefix = {'UnitData': 'CUnit', 'AbilData': 'CAbil', 'EffectData': 'CEffect'}[name]
    cache = _CATALOG
    if cache.get('files') is not files:
        root = ET.Element('Catalog')
        for n in sorted(norm(files)):
            low = n.lower()
            if ('/gamedata/' in low or low.startswith('gamedata/')) and low.endswith('.xml'):
                try:
                    el = ET.fromstring(norm(files)[n])
                except ET.ParseError as e:
                    raise ValueError('%s: %s' % (n, e))
                for c in el:
                    if isinstance(c.tag, str):
                        root.append(c)
        cache.clear()
        cache.update(files=files, root=root)
    out = ET.Element('Catalog')
    for c in cache['root']:
        if c.tag.startswith(prefix):
            out.append(c)
    return out


_CATALOG = {}


def child_value(e, tag):
    for k in e:
        if k.tag == tag and k.get('value') is not None:
            return k.get('value')
    return None


def btn_attr(b, name):
    if b.get(name) is not None:
        return b.get(name)
    return child_value(b, name)


def merge_unit_cards(base_cards, base_abils, e):
    cards = copy.deepcopy(base_cards)
    abils = list(base_abils)
    for c in e.findall('CardLayouts'):
        ci = c.get('index')
        if ci is None:
            cards.append([])
            idx = len(cards) - 1
        else:
            idx = int(ci)
            while len(cards) <= idx:
                cards.append([])
        if c.get('removed') == '1':
            cards[idx] = []
            continue
        card = cards[idx]
        nxt = 0
        for b in c.findall('LayoutButtons'):
            bi = b.get('index')
            if bi is None:
                j = len(card)
                card.append(None)
            else:
                j = int(bi)
                while len(card) <= j:
                    card.append(None)
            if b.get('removed') == '1':
                card[j] = None
                continue
            cur = dict(card[j] or {})
            for k in ('Face', 'Type', 'AbilCmd', 'Row', 'Column', 'SubmenuCardId'):
                v = btn_attr(b, k)
                if v is not None:
                    cur[k] = v
            card[j] = cur
        nxt += 1
    for a in e.findall('AbilArray'):
        idx = a.get('index')
        if idx is None:
            if a.get('removed') == '1':
                abils = ['' if x == a.get('Link') else x for x in abils]
            else:
                abils.append(a.get('Link') or '')
            continue
        j = int(idx)
        while len(abils) <= j:
            abils.append('')
        abils[j] = '' if a.get('removed') == '1' else (a.get('Link') or abils[j])
    return cards, abils


class Model:
    def __init__(self, files):
        self.files = norm(files)
        self.units = {}
        sc = stock_cards()
        ud = gamedata(self.files, 'UnitData')
        map_units = {}
        if ud is not None:
            for e in ud:
                if e.tag.startswith('CUnit') and e.get('id'):
                    map_units.setdefault(e.get('id'), []).append(e)
        self.map_unit_ids = set(map_units)
        self.unit_layers = map_units
        ids = set(sc) | set(map_units)
        # resolve parents first
        parent = {}
        for uid, layers in map_units.items():
            for e in layers:
                if e.get('parent'):
                    parent[uid] = e.get('parent')
        self.parent = parent
        order = sorted(ids, key=lambda u: (u in parent, u))
        for uid in order:
            self._build(uid, map_units, sc, set())
        self.abils = {}
        for aid, d in stock_abils().items():
            self.abils[aid] = {'cls': d.get('tag'), 'info': copy.deepcopy(d.get('info', {})), 'cmd': dict(d.get('cmd', {}))}
        ad = gamedata(self.files, 'AbilData')
        if ad is not None:
            for e in ad:
                if not e.tag.startswith('CAbil') or not e.get('id'):
                    continue
                aid = e.get('id')
                if aid not in self.abils:
                    p = e.get('parent')
                    self.abils[aid] = copy.deepcopy(self.abils.get(p, {'cls': e.tag, 'info': {}, 'cmd': {}}))
                    self.abils[aid]['cls'] = e.tag if not p else self.abils[aid]['cls']
                a = self.abils[aid]
                for c in e.findall('InfoArray'):
                    slot = c.get('index')
                    if slot is None:
                        slot = str(len(a['info']))
                    if c.get('removed') == '1':
                        a['info'].pop(slot, None)
                        continue
                    cur = dict(a['info'].get(slot, {}))
                    units = [c.get('Unit')] if c.get('Unit') else []
                    units += [u.get('value') for u in c.findall('Unit') if u.get('value') and u.get('removed') != '1']
                    if units:
                        cur['units'] = units
                        cur['target'] = units[-1]
                    for b in c.findall('Button'):
                        if b.get('Requirements') is not None:
                            cur['req'] = b.get('Requirements')
                    a['info'][slot] = cur
                for c in e.findall('CmdButtonArray'):
                    if c.get('Requirements') is not None:
                        a['cmd'][c.get('index')] = c.get('Requirements')

    def _build(self, uid, map_units, sc, seen):
        if uid in self.units or uid in seen:
            return
        seen.add(uid)
        layers = map_units.get(uid, [])
        p = self.parent.get(uid)
        if p:
            self._build(p, map_units, sc, seen)
            base = self.units.get(p)
        else:
            base = None
        if base is None:
            s = sc.get(uid) if not p else None
            cards = copy.deepcopy(s['cards']) if s else []
            abils = list(s['abils']) if s else []
        else:
            cards, abils = copy.deepcopy(base[0]), list(base[1])
        for e in layers:
            cards, abils = merge_unit_cards(cards, abils, e)
        self.units[uid] = (cards, abils)

    def hidden_helper(self, uid):
        """Units marked both NoDraw and Unselectable are hidden helper units, not player content."""
        chain = [uid]
        while self.parent.get(chain[-1]) and self.parent[chain[-1]] not in chain:
            chain.append(self.parent[chain[-1]])
        flags = {}
        ud = self.unit_layers
        for c in reversed(chain):
            for e in ud.get(c, []):
                for f in e.findall('FlagArray'):
                    if f.get('value') is not None:
                        flags[f.get('index')] = f.get('value')
        return flags.get('NoDraw') == '1' and flags.get('Unselectable') == '1'

    def custom_units(self):
        st = stock_units()
        out = []
        for uid in sorted(self.map_unit_ids):
            if uid in st:
                continue
            p = self.parent.get(uid)
            if p == 'MISSILE' or EXEMPT_RE.search(uid) or self.hidden_helper(uid):
                continue
            out.append(uid)
        return out

    def produced(self, aid, cmd):
        a = self.abils.get(aid)
        if not a:
            return []
        cls = a['cls'] or ''
        info = a['info']
        if cls in ('CAbilMorph', 'CAbilMorphPlacement'):
            if cmd != 'Execute':
                return []
            res = []
            for s, d in info.items():
                res += d.get('units') or ([d['target']] if d.get('target') else [])
            return [u for u in res if u]
        d = info.get(cmd)
        if not d:
            return []
        return d.get('units') or ([d['target']] if d.get('target') else [])

    def production_buttons(self):
        """Produced unit -> list of (producer, abil, cmd). Mode switches (burrow, unburrow, root, lift) are not production."""
        out = {}
        for prod, (cards, abils) in self.units.items():
            if is_mode_form(prod, self):
                continue
            have = set(a for a in abils if a)
            for card in cards:
                for b in card:
                    if not b or not b.get('AbilCmd') or ',' not in b.get('AbilCmd', ''):
                        continue
                    aid, cmd = b['AbilCmd'].split(',')[:2]
                    if aid not in have:
                        continue
                    for u in self.produced(aid, cmd):
                        if self.is_mode_switch(prod, aid, u):
                            continue
                        out.setdefault(u, []).append((prod, aid, cmd))
        return out

    def is_mode_switch(self, prod, aid, target):
        a = self.abils.get(aid) or {}
        if (a.get('cls') or '') not in ('CAbilMorph', 'CAbilMorphPlacement'):
            return False
        if MODE_RE.search(aid):
            return True
        # a reverse morph back to the same producer makes the pair a mode switch
        for other in self.units.get(target, ([], []))[1]:
            if other and other != aid and prod in self.produced(other, 'Execute'):
                oa = self.abils.get(other) or {}
                if (oa.get('cls') or '') in ('CAbilMorph', 'CAbilMorphPlacement'):
                    return True
        return False

    def spawned(self):
        """Units created by a spawn effect of an ability that is on a producer's command card."""
        effects = {}
        ed = gamedata(self.files, 'EffectData')
        if ed is not None:
            for e in ed:
                if e.get('id'):
                    effects[e.get('id')] = e
        ability_effects = {}
        ad = gamedata(self.files, 'AbilData')
        if ad is not None:
            for e in ad:
                if e.tag.startswith('CAbil') and e.get('id'):
                    refs = [x.get('value') for x in e.iter() if x.tag in ('Effect', 'EffectArray', 'InitialEffect') and x.get('value')]
                    ability_effects.setdefault(e.get('id'), []).extend(refs)

        def created(eid, seen):
            if eid in seen or eid not in effects:
                return set()
            seen.add(eid)
            e = effects[eid]
            res = set()
            if e.tag == 'CEffectCreateUnit':
                for x in e:
                    if x.tag in ('SpawnUnit', 'Unit') and x.get('value'):
                        res.add(x.get('value'))
            for x in e.iter():
                if x is e:
                    continue
                for k in ('value', 'Value', 'Effect', 'EffectArray', 'Link'):
                    v = x.get(k)
                    if v and v in effects:
                        res |= created(v, seen)
            return res

        out = {}
        for prod, (cards, abils) in self.units.items():
            if is_mode_form(prod, self):
                continue
            have = set(a for a in abils if a)
            for card in cards:
                for b in card:
                    if not b or not b.get('AbilCmd') or ',' not in b['AbilCmd']:
                        continue
                    aid, cmd = b['AbilCmd'].split(',')[:2]
                    if aid not in have or aid not in ability_effects:
                        continue
                    for eid in ability_effects[aid]:
                        for u in created(eid, set()):
                            out.setdefault(u, []).append((prod, aid, cmd))
        return out


MODE_RE = re.compile(r'Burrow|Unburrow|Uproot|Root$|Lift$|Land$', re.I)


def is_mode_form(uid, m=None):
    return bool(re.search(r'(Burrowed|Uprooted)$', uid or ''))


def availability(files):
    files = norm(files)
    for n in EMBEDDED:
        if n in files:
            try:
                d = json.loads(decode(files[n]))
                return {p: set(v.get('hidden_units', [])) for p, v in d.get('players', {}).items()}
            except ValueError:
                return {}
    return {}


def scripts(files):
    return '\n'.join(decode(b) for n, b in norm(files).items() if n.lower().endswith('.galaxy'))


def strip(script):
    return re.sub(r'//[^\n]*|/\*.*?\*/', ' ', script, flags=re.S)


def loops(script):
    """Yield (loop variable, body) for for-loops."""
    for m in re.finditer(r'\bfor\s*\(\s*(\w+)\s*=[^;]*;[^;]*;[^)]*\)\s*\{', script):
        depth, i = 1, m.end()
        while i < len(script) and depth:
            if script[i] == '{':
                depth += 1
            elif script[i] == '}':
                depth -= 1
            i += 1
        yield m.group(1), script[m.end():i - 1]


def lock_info(script):
    """Read literal TechTreeUnitAllow locks and table-driven ownership/lock loops.
    Returns (global locks, table {unit: set of allowed roles}, role tables present)."""
    script = strip(script)
    glob = set()
    enabled = set(re.findall(r'TechTreeUnitAllow\s*\(\s*[^,]+,\s*"(\w+)"\s*,\s*true\s*\)', script))
    for u in re.findall(r'TechTreeUnitAllow\s*\(\s*[^,]+,\s*"(\w+)"\s*,\s*false\s*\)', script):
        if u not in enabled:
            glob.add(u)
    strings, ints = {}, {}
    for m in re.finditer(r'\b(\w+)\s*\[\s*(\d+)\s*\]\s*=\s*"(\w+)"\s*;', script):
        strings.setdefault(m.group(1), {})[m.group(2)] = m.group(3)
    for m in re.finditer(r'\b(\w+)\s*\[\s*(\d+)\s*\]\s*=\s*(\w+)\s*;', script):
        if not m.group(3) == '':
            ints.setdefault(m.group(1), {})[m.group(2)] = m.group(3)
    consts = dict(re.findall(r'\bconst\s+int\s+(\w+)\s*=\s*(\d+)\s*;', script))
    disabled, allowed = {}, {}
    for var, body in loops(script):
        for m in re.finditer(r'TechTreeUnitAllow\s*\(\s*[^,]+,\s*(\w+)\s*\[\s*%s\s*\]\s*,\s*(true|false)\s*\)' % re.escape(var), body):
            arr, val = m.group(1), m.group(2)
            table = strings.get(arr)
            if not table:
                continue
            # condition immediately before this call on the same statement
            pre = body[body.rfind(';', 0, m.start()) + 1:m.start()]
            role_arr = re.findall(r'\b(\w+)\s*\[\s*%s\s*\]' % re.escape(var), pre)
            role_arr = [r for r in role_arr if r != arr]
            for idx, u in table.items():
                if val == 'false' and not role_arr:
                    disabled[u] = disabled.get(u) or 'unconditional'
                elif val == 'true' and role_arr:
                    for r in role_arr:
                        if idx in ints.get(r, {}):
                            v = ints[r][idx]
                            allowed.setdefault(u, set()).add(consts.get(v, v))
    owned = {u: set(allowed.get(u, set())) for u in disabled}
    return glob, owned


def player_roles(avail, owned):
    """Match each declared player to the table roles whose units are visible to that player (best overlap)."""
    roles = sorted({r for rs in owned.values() for r in rs})
    out = {}
    for player, hidden in avail.items():
        best, score = None, 0
        for r in roles:
            units = {u for u, rs in owned.items() if r in rs}
            visible = len(units - set(hidden))
            wrong = len(units & set(hidden))
            sc = visible - wrong
            if sc > score:
                best, score = r, sc
        out[player] = best
    return out


def with_notes(path, files, extra=()):
    """Add the build's own design brief and design notes beside the map or mod."""
    out = dict(norm(files))
    texts = []
    if path:
        p = os.path.abspath(path)
        dirs = [os.path.dirname(p)]
        if os.path.isdir(p):
            dirs.insert(0, p)
        for d in dirs:
            for n in ('Design_Brief.md', 'Design_Note.md'):
                fp = os.path.join(d, n)
                if os.path.isfile(fp):
                    with open(fp, encoding='utf-8', errors='replace') as f:
                        texts.append(f.read())
    for fp in extra:
        with open(fp, encoding='utf-8', errors='replace') as f:
            texts.append(f.read())
    if texts:
        out['_external_design_notes.md'] = '\n'.join(texts).encode('utf-8')
    return out


def notes(files):
    txt = '\n'.join(decode(b) for n, b in norm(files).items() if n.lower().endswith('.md'))
    return set(NOTE_RE.findall(txt))


def replacements(files):
    """Declared replacements: REPLACES: <custom unit> :: <stock unit>[ :: <player>;<player>] in a Markdown note."""
    files = norm(files)
    txt = '\n'.join(decode(b) for n, b in files.items() if n.lower().endswith('.md'))
    out = []
    for m in re.finditer(r'^[ \t]*(?:[-*][ \t]+)?REPLACES:[ \t]*(\w+)[ \t]*::[ \t]*(\w+)(?:[ \t]*::[ \t]*([^\n]+))?[ \t]*$', txt, re.M):
        players = [p.strip() for p in (m.group(3) or '').split(';') if p.strip()]
        out.append((m.group(1), m.group(2), players))
    return out


def check_files(files, unittest_files=None):
    rows = []
    try:
        m = Model(files)
    except Exception as e:
        return [('FAIL', '%s cannot read GameData: %s' % (RULE, e))]
    custom = m.custom_units()
    if not custom:
        return [('PASS', '%s no custom units or buildings' % RULE)]
    prod = m.production_buttons()
    spawned = m.spawned()
    exempt = notes(files)
    script = scripts(files)
    glob, owned = lock_info(script)
    avail = availability(files)
    roles = player_roles(avail, owned)

    def locked_for_player(u, player):
        if u in glob:
            return True
        if u in owned:
            r = roles.get(player)
            if r is None:
                return False
            return r not in owned[u]
        return False

    def locked_everywhere(u):
        if u in glob:
            return True
        return u in owned and not owned[u]

    for u in custom:
        if u in exempt or locked_everywhere(u):
            continue
        paths = prod.get(u, []) + spawned.get(u, [])
        if not paths:
            rows.append(('FAIL', '%s %s has no producer command-card button that produces it (button -> AbilCmd -> info slot -> unit). '
                         'Fix: add the button on its producer, or document PRODUCE_OK: %s :: <reason> if it is spawned or placed by script' % (RULE, u, u)))
            continue
        # the custom unit must be available to at least one declared player
        if avail and all(u in h for h in avail.values()):
            rows.append(('FAIL', '%s %s is hidden for every declared player. Fix: make it available to its player(s) or document PRODUCE_OK: %s :: <reason>' % (RULE, u, u)))

    # replaced stock units
    checks = []  # (player or None, stock unit, reason)
    for player, hidden in sorted(avail.items()):
        for u in sorted(hidden):
            if u in stock_units():
                checks.append((player, u, 'is hidden for %s' % player))
    for cust, old, players in replacements(files):
        targets = players or [p for p in sorted(avail) if cust not in avail[p]]
        if targets:
            for p in targets:
                checks.append((p, old, 'is replaced by %s for %s' % (cust, p)))
        else:
            checks.append((None, old, 'is replaced by %s' % cust))

    # An ownership table lists every unit that belongs to a player role. A stock unit that is declared hidden for some
    # players, belongs to no role and is not locked, while a custom unit derived from it belongs to a role, is the
    # stock unit that the custom one replaces.
    if owned:
        for cust in custom:
            u = m.parent.get(cust)
            if not u or u not in stock_units() or cust not in owned:
                continue
            if u in owned or u in glob:
                continue
            if not any(u in h for h in avail.values()):
                continue
            for player in sorted(avail):
                r = roles.get(player)
                if r is not None and r in owned[cust] and u not in avail[player]:
                    checks.append((player, u, 'is replaced by %s for %s' % (cust, player)))

    seen = set()
    for player, u, why in checks:
        if (player, u) in seen:
            continue
        seen.add((player, u))
        paths = list(prod.get(u, [])) + list(spawned.get(u, []))
        if player is not None:
            hidden = avail.get(player, set())
            # a producer hidden from this player cannot produce for it, unless the producer is a shared starting unit
            paths = [p for p in paths if p[0] not in hidden or not locked_for_player(p[0], player)]
        if not paths:
            continue
        locked = locked_everywhere(u) if player is None else locked_for_player(u, player)
        if not locked:
            rows.append(('FAIL', '%s stock %s %s but is still producible through %s and not locked. '
                         'Fix: remove its button or lock the unit for that player' % (RULE, u, why, ', '.join(sorted({'%s %s,%s' % p for p in paths})))))

    if unittest_files is not None:
        rows += check_unittest(unittest_files, [u for u in custom if not locked_everywhere(u)], prod, exempt, spawned, mod=files)
    if not any(s == 'FAIL' for s, _ in rows):
        rows.append(('PASS', '%s %d custom units/buildings producible through producer command cards; replaced stock units not producible' % (RULE, len(custom))))
    return rows


def harness(ufiles, mod=None, same=False):
    """Only the unit test code: the embedded game and AI code does not count as a production test."""
    uf = norm(ufiles)
    mf = norm(mod) if mod is not None and not same else {}
    if mf and {k: v for k, v in mf.items() if k.lower().endswith('.galaxy')} == {k: v for k, v in uf.items() if k.lower().endswith('.galaxy')}:
        mf = {}  # the unit test map itself is also the input
    parts = []
    import checks_unittest_parallel as UTP
    mod_funcs = set()
    for n, b in mf.items():
        if n.lower().endswith('.galaxy'):
            mod_funcs.update(fn for fn, _, _ in UTP._extract_functions(strip(decode(b))))
    for n, b in uf.items():
        if not n.lower().endswith('.galaxy'):
            continue
        raw = decode(b)
        if '// ===== end library =====' in raw:
            raw = raw.split('// ===== end library =====', 1)[1]
        clean = strip(raw)
        funcs = UTP._extract_functions(clean)
        if mod_funcs:
            remove = mod_funcs
        elif not any('// ===== end library =====' in decode(x) for k, x in uf.items() if k.lower().endswith('.galaxy')):
            # without the mod or a marker, a unit test still names its harness functions with a test prefix
            ut = [fn for fn, _, _ in funcs if re.match(r'(ut_|unitTest|UnitTest|Test_)', fn)]
            remove = {fn for fn, _, _ in funcs} - set(ut) if ut else set()
        else:
            remove = set()
        for fn, _, body in funcs:
            if fn in remove and body:
                clean = clean.replace(body, ' ', 1)
        parts.append(clean)
    return '\n'.join(parts)


def check_unittest(ufiles, custom, prod, exempt, spawned=None, mod=None):
    rows = []
    spawned = spawned or {}
    import checks_unittest_parallel as UTP
    text = harness(ufiles, mod, same=ufiles is mod)
    funcs = UTP._extract_functions(text)
    # functions that forward a string parameter to UnitCreate are direct-spawn helpers
    helpers = {}
    for name, _, body in funcs:
        hm = re.search(r'\b%s\s*\(([^;{}]*)\)\s*\{' % re.escape(name), text)
        if not hm:
            continue
        params = [x.strip() for x in hm.group(1).split(',') if x.strip()]
        for i, prm in enumerate(params):
            bits = prm.split()
            if len(bits) >= 2 and bits[0] == 'string':
                if re.search(r'\bUnitCreate\s*\(\s*[^,]+,\s*%s\b' % re.escape(bits[-1]), body):
                    helpers[name] = i

    def split(args):
        out, depth, cur, q = [], 0, '', False
        for ch in args:
            if ch == '"':
                q = not q
            if not q:
                if ch in '([{':
                    depth += 1
                elif ch in ')]}':
                    depth -= 1
                elif ch == ',' and depth == 0:
                    out.append(cur.strip())
                    cur = ''
                    continue
            cur += ch
        if cur.strip():
            out.append(cur.strip())
        return out

    def calls(code, name):
        for m in re.finditer(r'\b%s\s*\(' % re.escape(name), code):
            i, depth, q = m.end(), 1, False
            while i < len(code) and depth:
                ch = code[i]
                if ch == '"':
                    q = not q
                elif not q and ch == '(':
                    depth += 1
                elif not q and ch == ')':
                    depth -= 1
                i += 1
            yield split(code[m.end():i - 1])

    # ignore the embedded game library AI when it is the same file set? only count harness-like functions if distinguishable
    created = set()
    direct = dict(helpers)
    direct['UnitCreate'] = 1
    for name, i in direct.items():
        for args in calls(text, name):
            if len(args) > i:
                mm = re.fullmatch(r'"(\w+)"', args[i])
                if mm:
                    created.add(mm.group(1))

    allprod = {u: list(v) for u, v in prod.items()}
    for u, v in spawned.items():
        allprod.setdefault(u, []).extend(v)

    def resolve(aid, idx):
        res = set()
        for u, paths in allprod.items():
            for _, a, cmd in paths:
                if a != aid:
                    continue
                mm = re.match(r'(Train|Build)(\d+)$', cmd)
                if mm and int(mm.group(2)) - 1 == idx:
                    res.add(u)
                elif cmd == 'Execute' and idx == 0:
                    res.add(u)
        return res

    ordered = set()
    for args in calls(text, 'AbilityCommand'):
        if len(args) == 2 and re.fullmatch(r'"\w+"', args[0]) and args[1].isdigit():
            ordered |= resolve(args[0].strip('"'), int(args[1]))

    # helper functions that take the ability/command index as parameters and issue that order for a positive test
    for name, _, body in funcs:
        orders = list(calls(body, 'AbilityCommand'))
        if not orders:
            continue
        hm = re.search(r'\b%s\s*\(([^;{}]*)\)\s*\{' % re.escape(name), text)
        if not hm:
            continue
        params = [x.strip().split()[-1] for x in hm.group(1).split(',') if x.strip()]
        for o in orders:
            if len(o) != 2:
                continue
            if (o[1] in params or o[1].isdigit()) and (o[0] in params or o[1] in params) and (o[0] in params or re.fullmatch(r'"\w+"', o[0])):
                for args in calls(text, name):
                    if len(args) != len(params):
                        continue
                    # skip calls that declare an expected rejection
                    if any(a == 'false' for a in args):
                        continue
                    aa = args[params.index(o[0])] if o[0] in params else o[0]
                    cc = args[params.index(o[1])] if o[1] in params else o[1]
                    if re.fullmatch(r'"\w+"', aa) and cc.isdigit():
                        ordered |= resolve(aa.strip('"'), int(cc))

    for u in custom:
        if u in exempt or u not in allprod:
            continue
        if u in spawned and u not in prod:
            continue
        if u not in ordered:
            how = 'is only created directly' if u in created else 'is never produced through its real command'
            rows.append(('FAIL', '%s unit test: %s %s in the test script. Fix: issue the producer command and assert the produced unit type' % (RULE, u, how)))
    if not rows:
        rows.append(('PASS', '%s unit test produces every custom unit through its real production command' % RULE))
    return rows


def rows_for(test, mod=None):
    from sc2forge import reader
    def load(p):
        if p.lower().endswith('.galaxy'):
            with open(p, 'rb') as f:
                return {os.path.basename(p): f.read()}
        return reader.read_folder(p) if os.path.isdir(p) else reader.read_archive(p)
    try:
        ut = load(test)
        base = with_notes(mod, load(mod)) if mod else with_notes(test, ut)
        return check_files(base, ut)
    except Exception as e:
        return [('FAIL', '%s cannot check producibility: %s' % (RULE, e))]


def unittest_rows_for(test, mod):
    """Only the unit-test part, for a caller that already ran the mod's production check."""
    rows = rows_for(test, mod)
    return [(st, msg) for st, msg in rows
            if ' unit test' in msg or 'cannot ' in msg]


def check_map(c):
    try:
        import checks_unittest_display as UTD
        ut = c.files if UTD.is_unit_test(getattr(c, 'path', ''), c.files) else None
        return check_files(with_notes(getattr(c, 'path', ''), c.files), ut)
    except Exception as e:
        return [('FAIL', '%s cannot check producibility: %s' % (RULE, e))]


def main(argv=None):
    import argparse
    from sc2forge import reader
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('path')
    ap.add_argument('--unit-test')
    ap.add_argument('--notes', action='append', default=[])
    a = ap.parse_args(argv)
    try:
        files = with_notes(a.path, reader.read_folder(a.path) if os.path.isdir(a.path) else reader.read_archive(a.path), a.notes)
        ut = None
        if a.unit_test:
            if a.unit_test.lower().endswith('.galaxy'):
                with open(a.unit_test, 'rb') as f:
                    ut = {os.path.basename(a.unit_test): f.read()}
            else:
                ut = reader.read_folder(a.unit_test) if os.path.isdir(a.unit_test) else reader.read_archive(a.unit_test)
        else:
            import checks_unittest_display as UTD
            if UTD.is_unit_test(a.path, files):
                ut = files
    except Exception as e:
        print('FAIL %s unreadable input: %s' % (RULE, e), file=sys.stderr)
        return 2
    rows = check_files(files, ut)
    for st, msg in rows:
        print('%-4s %s' % (st, msg))
    return 1 if any(st == 'FAIL' for st, _ in rows) else 0


if __name__ == '__main__':
    sys.exit(main())
