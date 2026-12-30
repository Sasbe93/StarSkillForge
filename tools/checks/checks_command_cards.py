#!/usr/bin/env python3
"""GEN-UI-02: every player's visible command card is compact and has no two buttons on the same slot.

  python3 tools/checks/checks_command_cards.py <map.SC2Map | mod.SC2Mod | folder> [--availability cards.json]

Per-player availability is read from literal TechTree*Allow script calls, from Show requirements, and from an optional
JSON declaration embedded as StarSkillForge/command_cards.json (or given with --availability):
  {"players": {"1": {"hidden_units": ["Roach"], "hidden_abilities": ["Stimpack"], "hidden_upgrades": [],
                     "requirements": {"ShowRed": true},
                     "cards": {"Larva": {"hidden": ["Overlord"]}}}},
   "tiers": {"Drone": 1, "Roach": 2}}
A card may instead list "visible" (the complete set of visible buttons) or "skip": "<reason>". Design notes can declare
the same with COMMAND_CARD_HIDDEN: <unit or *> :: <player or hero> :: <buttons, comma separated> and
COMMAND_CARD_VISIBLE with the same syntax. A button is named by its Face, AbilCmd or produced unit.
COMMAND_CARD_OK: <unit or unit/card index> :: <reason> exempts one documented card.
Static only: a pass does not prove the layout in game."""
import copy, functools, gzip, json, os, re, sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path[:0] = [p for p in (HERE, TOOLS, os.path.join(TOOLS, 'lib')) if p not in sys.path]
import checks_morph_unlocks as M
from scan_command_cards import merge_cards, merge_abilities

RULE = 'GEN-UI-02'
TABLE = os.path.join(HERE, 'data', 'stock_command_cards.json.gz')
ROWS, COLS = 3, 5
EMBEDDED = ('StarSkillForge\\command_cards.json', 'VibeStarForge\\command_cards.json')
DECL_RE = re.compile(r'^[ \t]*(?:[-*][ \t]+)?COMMAND_CARD_(HIDDEN|VISIBLE):[ \t]*(\S+)[ \t]*::[ \t]*(\S.*?)[ \t]*::[ \t]*(.*?)[ \t]*$', re.M)
PRODUCTION = ('CAbilTrain', 'CAbilWarpTrain', 'CAbilBuild', 'CAbilResearch')


@functools.lru_cache(maxsize=1)
def stock_data():
    with gzip.open(TABLE, 'rt', encoding='utf-8') as f:
        return json.load(f)['stacks']


@functools.lru_cache(maxsize=1)
def stock():
    return {name: {u: d['cards'] for u, d in data['units'].items() if d['cards']}
            for name, data in stock_data().items()}


def decode(b):
    return b.decode('utf-8-sig', 'replace') if isinstance(b, (bytes, bytearray)) else str(b)


def label(b):
    return b.get('Face') or b.get('AbilCmd') or b.get('Type') or '?'


def is_cancel(b):
    """Cancellation and construction-only buttons: several of them share the bottom-right slot in different states."""
    if b.get('Type') == 'CancelSubmenu':
        return True
    abil, _, cmd = (b.get('AbilCmd') or '').partition(',')
    cmd = cmd.lower()
    return cmd in ('cancel', 'cancellast', 'cancelall', 'cancelqueue', 'abort') or (
        abil == 'BuildInProgress' and cmd in ('halt', 'cancel')) or (
        b.get('Face') in ('Cancel', 'CancelBuilding') and cmd == 'halt')


def live(b):
    return bool(b) and b.get('Type') != 'Undefined' and b.get('AbilCmd') != '255,255' and any(b.get(k) for k in ('Face', 'AbilCmd', 'Type'))


def position(b):
    out = []
    for k, lim in (('Row', ROWS), ('Column', COLS)):
        v = b.get(k, '0')
        try:
            n = int(v)
        except (TypeError, ValueError):
            raise ValueError('button %s has invalid %s %r' % (label(b), k, v))
        if not 0 <= n < lim:
            raise ValueError('button %s has %s %d outside the 3 x 5 command card' % (label(b), k, n))
        out.append(n)
    return tuple(out)


def exclusive(a, b):
    """True when two buttons cannot be shown together because their Show conditions contradict."""
    ca, cb = a.get('_conditions', {}), b.get('_conditions', {})
    if any(k in cb and cb[k] != v for k, v in ca.items()):
        return True
    ra, rb = a.get('_ranges', {}), b.get('_ranges', {})
    return any(k in rb and not intersect(v, rb[k]) for k, v in ra.items())


INF = float('inf')


def intersect(a, b):
    out = []
    for lo1, lc1, hi1, hc1 in a:
        for lo2, lc2, hi2, hc2 in b:
            if lo1 > lo2:
                lo, lc = lo1, lc1
            elif lo2 > lo1:
                lo, lc = lo2, lc2
            else:
                lo, lc = lo1, lc1 and lc2
            if hi1 < hi2:
                hi, hc = hi1, hc1
            elif hi2 < hi1:
                hi, hc = hi2, hc2
            else:
                hi, hc = hi1, hc1 and hc2
            if lo < hi or (lo == hi and lc and hc):
                out.append((lo, lc, hi, hc))
    return out


def comparison(cat, n, positive=True):
    node = cat['node'].get(n) or {}
    tag = node.get('tag')
    ops = [v for _, v in M.ordered(node.get('ops') or {})]
    if tag == 'CRequirementNot' and ops:
        inner = cat['node'].get(ops[0]) or {}
        if inner.get('tag') != 'CRequirementNot':
            return comparison(cat, ops[0], not positive)
    if tag not in ('CRequirementEq', 'CRequirementLT', 'CRequirementLTE', 'CRequirementGT', 'CRequirementGTE') or len(ops) != 2:
        return None
    left, right = ops
    k = constant(cat, right)
    if k is None or left not in cat['node']:
        return None
    other = cat['node'][left]
    count = other.get('count')
    key = (other.get('tag'), count.get('Link'), count.get('State') or '') if count else ('node', left, '')
    below = [(-INF, False, k, False)]
    above = [(k, False, INF, False)]
    equal = [(k, True, k, True)]
    ranges = {
        'CRequirementEq': equal,
        'CRequirementLT': below,
        'CRequirementLTE': below + equal,
        'CRequirementGT': above,
        'CRequirementGTE': above + equal,
    }[tag]
    if not positive:
        inverse = {
            'CRequirementEq': below + above,
            'CRequirementLT': above + equal,
            'CRequirementLTE': above,
            'CRequirementGT': below + equal,
            'CRequirementGTE': below,
        }
        ranges = inverse[tag]
    return key, ranges


PRODUCE = ('CAbilTrain', 'CAbilWarpTrain', 'CAbilBuild')


def balanced_block(n):
    """Target slots for n production/build buttons: first two rows split evenly and widened to the right,
    the third row only above 10 buttons. Returns a list of (row, column)."""
    if n <= 0:
        return []
    if n <= 10:
        top = (n + 1) // 2
        counts = [top, n - top]
    else:
        counts = [5, 5, n - 10]
    return [(r, c) for r, k in enumerate(counts) for c in range(k)]


def block_text(n):
    counts = [0, 0, 0]
    for r, _ in balanced_block(n):
        counts[r] += 1
    return '+'.join(str(x) for x in counts if x)


def check_production_block(buttons, players):
    """GEN-UI-02: production/build buttons form a balanced block over the first two rows, per player."""
    out = []
    for player in sorted(players, key=str):
        access = players[player]
        prod = []
        for i, b in enumerate(buttons):
            if not live(b) or is_cancel(b) or b.get('_tag') not in PRODUCE:
                continue
            if access is not None and i not in access and not (names_of(b) & set(x for x in access if isinstance(x, str))):
                continue
            try:
                prod.append((position(b), label(b)))
            except ValueError:
                continue
        # Buttons that share a slot because their requirements exclude each other count once.
        slots = sorted({p for p, _ in prod})
        n = len(slots)
        if n < 3:
            continue
        want = balanced_block(n)
        if slots != want:
            have = [0, 0, 0]
            for r, _ in slots:
                have[r] += 1
            out.append(('block', player, '%d production/build buttons are laid out as %s (%s); use a balanced block over the '
                        'first two rows, %s, starting top left and ordered by tech tier'
                        % (n, '+'.join(str(x) for x in have if x), ', '.join(l for _, l in sorted(prod)), block_text(n))))
    return out


def check_card_layout(buttons, players, tiers=None, block_layout=False):
    """Check one 3 x 5 card.

    buttons: list of dicts with Face, AbilCmd, Row, Column (LayoutButtons attributes).
    players: {player or hero: accessible button names}. Accessible may be None (all buttons visible) or a collection of
             integer indices into buttons, or a collection of names matched against Face, AbilCmd, target or produced unit.
    Returns a list of (kind, player, message), kind = overlap | gap | row-gap | tier | invalid.
    """
    balanced_players = set()
    out = []
    for player in sorted(players, key=str):
        access = players[player]
        visible = []
        for i, b in enumerate(buttons):
            if not live(b):
                continue
            if access is not None and i not in access and not (names_of(b) & set(x for x in access if isinstance(x, str))):
                continue
            try:
                pos = position(b)
            except ValueError as ex:
                out.append(('invalid', player, str(ex) + '; set Row 0-2 and Column 0-4'))
                continue
            visible.append((pos, i, b))
        visible.sort(key=lambda x: (x[0], x[1]))

        by_pos = {}
        for pos, i, b in visible:
            for _, _, other in by_pos.get(pos, []):
                if is_cancel(b) and is_cancel(other):
                    continue
                if exclusive(b, other) or research_levels(b, other) or same_button(b, other):
                    continue
                out.append(('overlap', player, 'buttons %s and %s are both visible at row %d column %d; move one of them to a free slot'
                            % (label(other), label(b), pos[0], pos[1])))
            by_pos.setdefault(pos, []).append((pos, i, b))

        main = [(pos, i, b) for pos, i, b in visible if not is_cancel(b)]
        prod_slots = sorted({pos for pos, i, b in main if not is_cancel(b) and b.get('_tag') in PRODUCE})
        if block_layout and 3 <= len(prod_slots) <= 10 and prod_slots == balanced_block(len(prod_slots)):
            balanced_players.add(player)
        # A slot is full for this player unless every button in it is mutually conditional in a way that leaves it empty.
        occupied = set()
        for pos, items in by_pos.items():
            occupied.add(pos)
        for (r, c), i, b in main:
            # GEN-UI-03 dedicates the second row to passive buttons, even when the first row has free slots.
            if b.get('Type') == 'Passive' and r == 1:
                continue
            # A balanced production block deliberately puts half of its buttons in the second row.
            if player in balanced_players and r == 1 and not is_cancel(b) and b.get('_tag') in PRODUCE:
                continue
            free = [(rr, cc) for rr in range(r) for cc in range(COLS) if (rr, cc) not in occupied]
            if free:
                out.append(('gap', player, 'button %s is visible at row %d column %d while row %d column %d is free for this player; '
                            'fill the card from the top left for each player' % (label(b), r, c, free[0][0], free[0][1])))
        for (r, c), i, b in main:
            holes = [cc for cc in range(c) if (r, cc) not in occupied]
            passive_row = b.get('Type') == 'Passive' and r == 1
            if holes and (passive_row or not any((rr, cc) not in occupied for rr in range(r) for cc in range(COLS))):
                out.append(('row-gap', player, 'button %s at row %d column %d leaves column %d empty before it; group the buttons without gaps'
                            % (label(b), r, c, holes[0])))

        if tiers:
            highest = None
            for (r, c), i, b in main:
                t = next((tiers[n] for n in (b.get('AbilCmd'), b.get('Face'), b.get('_target')) if n and n in tiers), None)
                if t is None:
                    continue
                if highest is not None and t < highest[0]:
                    out.append(('tier', player, 'button %s (tech tier %s) at row %d column %d comes after %s (tech tier %s); '
                                'order this player\'s buttons by tech tier' % (label(b), t, r, c, highest[1], highest[0])))
                if highest is None or t > highest[0]:
                    highest = (t, label(b))

    return out


def same_button(a, b):
    """Repeated entries for exactly the same command display one button."""
    return tuple((a.get(k) or '').lower() for k in ('Face', 'Type', 'AbilCmd', 'Requirements')) == tuple(
        (b.get(k) or '').lower() for k in ('Face', 'Type', 'AbilCmd', 'Requirements'))


def research_levels(a, b):
    """Successive levels of one research line show one level at a time in the same slot."""
    if a.get('_tag') != 'CAbilResearch' or b.get('_tag') != 'CAbilResearch':
        return False
    aa = (a.get('AbilCmd') or '').partition(',')[0].lower()
    bb = (b.get('AbilCmd') or '').partition(',')[0].lower()
    if not aa or aa != bb:
        return False
    x = re.fullmatch(r'(.+?)(?:Level)?(\d+)', a.get('_target') or '')
    y = re.fullmatch(r'(.+?)(?:Level)?(\d+)', b.get('_target') or '')
    return bool(x and y and x.group(1).lower() == y.group(1).lower() and x.group(2) != y.group(2))


def names_of(b):
    return {x for x in (b.get('Face'), b.get('AbilCmd'), b.get('_target')) if x}


def strip_comments(s):
    pat = re.compile(r'"(?:\\.|[^"\\])*"|//[^\n]*|/\*.*?\*/', re.S)
    return pat.sub(lambda m: m.group(0) if m.group(0).startswith('"') else ' ', s)


def script_calls(s):
    s = strip_comments(s)
    for m in re.finditer(r'\b(TechTreeUnitAllow|TechTreeAbilityAllow|TechTreeUpgradeAllow)\s*\(', s):
        i, depth, quoted = m.end(), 1, False
        start = i
        args = []
        while i < len(s) and depth:
            ch = s[i]
            if quoted:
                if ch == '\\':
                    i += 2
                    continue
                if ch == '"':
                    quoted = False
            elif ch == '"':
                quoted = True
            elif ch == '(':
                depth += 1
            elif ch == ')':
                depth -= 1
                if not depth:
                    break
            elif ch == ',' and depth == 1:
                args.append(s[start:i].strip())
                start = i + 1
            i += 1
        args.append(s[start:i].strip())
        if len(args) == 3:
            yield m.group(1), args[0], args[1], args[2]


def ability_commands(cat, aid):
    a = cat['abil'].get(aid) or {}
    tag = a.get('tag')
    info = [k for k, _ in M.ordered(a.get('info', {}))]
    if tag in ('CAbilTrain', 'CAbilWarpTrain', 'CAbilBuild', 'CAbilResearch'):
        return info
    if tag in M.MORPHS:
        return ['Execute']
    return ['Execute']


def infer_scripts(cat, files):
    """Literal restrictions that no script call can undo. Returns players and whether unresolved calls touch abilities."""
    calls = []
    for n in sorted(files):
        if n.lower().endswith('.galaxy'):
            calls.extend(script_calls(decode(files[n])))

    parsed = []
    dynamic = False
    for fn, p, obj, allow in calls:
        kind = {'TechTreeUnitAllow': 'hidden_units', 'TechTreeAbilityAllow': 'hidden_abilities',
                'TechTreeUpgradeAllow': 'hidden_upgrades'}[fn]
        item = None
        if fn == 'TechTreeAbilityAllow':
            m = re.fullmatch(r'AbilityCommand\s*\(\s*"([^"]+)"\s*,\s*(\d+)\s*\)', obj)
            if m:
                aid, idx = m.group(1), int(m.group(2))
                a = cat['abil'].get(aid) or {}
                if a.get('tag') in ('CAbilTrain', 'CAbilWarpTrain', 'CAbilBuild', 'CAbilResearch'):
                    cmds = ability_commands(cat, aid)
                    if idx < len(cmds):
                        item = aid + ',' + cmds[idx]
                elif a.get('tag') in M.MORPHS or (a.get('tag') or '').startswith('CAbilEffect'):
                    if idx == 0:
                        item = aid + ',Execute'
        else:
            m = re.fullmatch(r'"([^"]+)"', obj)
            if m:
                item = m.group(1)
        player = p if p.isdigit() else None
        state = allow if allow in ('true', 'false') else None
        parsed.append((kind, player, item, state))
        if player is None or item is None or state is None:
            dynamic = True

    players = {}
    for kind, p, item, state in parsed:
        if state != 'false' or p is None or item is None:
            continue
        undone = False
        for k2, p2, i2, s2 in parsed:
            if k2 != kind or s2 == 'false':
                continue
            if (p2 is None or p2 == p) and (i2 is None or i2 == item):
                undone = True
                break
        if not undone:
            players.setdefault(p, {}).setdefault(kind, set()).add(item)
    return players, dynamic


def validate_declaration(d):
    if not isinstance(d, dict):
        raise ValueError('command-card availability must be a JSON object')
    unknown = set(d) - {'players', 'tiers', 'note'}
    if unknown:
        raise ValueError('unknown command-card availability keys: ' + ', '.join(sorted(unknown)))
    ps = d.get('players', {})
    if not isinstance(ps, dict):
        raise ValueError('players must be an object keyed by player or hero')
    for p, v in ps.items():
        if not isinstance(v, dict):
            raise ValueError('player %s must be an object' % p)
        bad = set(v) - {'hidden_units', 'hidden_abilities', 'hidden_upgrades', 'requirements', 'cards'}
        if bad:
            raise ValueError('player %s has unknown keys: %s' % (p, ', '.join(sorted(bad))))
        for k in ('hidden_units', 'hidden_abilities', 'hidden_upgrades'):
            if not isinstance(v.get(k, []), list) or not all(isinstance(x, str) for x in v.get(k, [])):
                raise ValueError('player %s %s must be a list of names' % (p, k))
        req = v.get('requirements', {})
        if not isinstance(req, dict) or not all(isinstance(x, bool) for x in req.values()):
            raise ValueError('player %s requirements must map names to true or false' % p)
        cards = v.get('cards', {})
        if not isinstance(cards, dict):
            raise ValueError('player %s cards must be an object' % p)
        for u, cv in cards.items():
            if not isinstance(cv, dict) or set(cv) - {'hidden', 'visible', 'skip'}:
                raise ValueError('player %s card %s accepts only hidden, visible or skip' % (p, u))
            for k in ('hidden', 'visible'):
                if k in cv and (not isinstance(cv[k], list) or not all(isinstance(x, str) for x in cv[k])):
                    raise ValueError('player %s card %s %s must be a list of button names' % (p, u, k))
            if 'skip' in cv and (not isinstance(cv['skip'], str) or len(cv['skip'].strip()) < 10):
                raise ValueError('player %s card %s skip needs a specific reason' % (p, u))
    tiers = d.get('tiers', {})
    if not isinstance(tiers, dict) or not all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in tiers.values()):
        raise ValueError('tiers must map buttons to numeric tech tiers')
    return d


def declarations(files, notes, availability=None):
    d = {'players': {}, 'tiers': {}}
    raw = None
    for n in EMBEDDED:
        if n in files:
            raw = decode(files[n])
            break
    if raw is not None:
        d = copy.deepcopy(validate_declaration(json.loads(raw)))
        d.setdefault('players', {})
        d.setdefault('tiers', {})
    if availability is not None:
        d = copy.deepcopy(validate_declaration(availability))
        d.setdefault('players', {})
        d.setdefault('tiers', {})
    for m in DECL_RE.finditer(notes or ''):
        kind, unit, p, rest = m.groups()
        items = [x.strip() for x in rest.split(',') if x.strip()]
        card = d['players'].setdefault(p, {}).setdefault('cards', {}).setdefault(unit, {})
        key = kind.lower()
        card[key] = list(dict.fromkeys(card.get(key, []) + items))
    return d


def show_node(cat, req):
    if not req:
        return ''
    return ((cat['req'].get(req) or {}).get('nodes') or {}).get('Show') or ''


def evaluate(cat, req, view, seen=()):
    """Three-valued visibility of a requirement: False hides, True or None keeps the button."""
    if not req:
        return True
    facts = view.get('requirements', {})
    if req in facts:
        return facts[req]
    return node_value(cat, show_node(cat, req), view, seen)


def constant(cat, n):
    node = cat['node'].get(n) or {}
    if node.get('tag') == 'CRequirementConst':
        try:
            return float(n)
        except ValueError:
            return None
    return None


def node_value(cat, n, view, seen=()):
    if not n:
        return True
    facts = view.get('requirements', {})
    if n in facts:
        return facts[n]
    if n in seen or n not in cat['node']:
        return None
    seen = seen + (n,)
    node = cat['node'][n]
    tag = node['tag']
    ops = [v for _, v in M.ordered(node.get('ops') or {})]
    if tag == 'CRequirementConst':
        c = constant(cat, n)
        return None if c is None else c != 0
    if tag in ('CRequirementAnd', 'CRequirementOr'):
        vals = [node_value(cat, x, view, seen) for x in ops]
        if tag == 'CRequirementAnd':
            if any(v is False for v in vals):
                return False
            return True if all(v is True for v in vals) else None
        if any(v is True for v in vals):
            return True
        return False if all(v is False for v in vals) else None
    if tag == 'CRequirementNot' and ops:
        v = node_value(cat, ops[0], view, seen)
        return None if v is None else not v
    if tag == 'CRequirementAllowUnit':
        return False if node.get('link') in view.get('hidden_units', ()) else None
    link = (node.get('count') or {}).get('Link')
    if tag == 'CRequirementCountUnit' and link in view.get('hidden_units', ()):
        return False
    if tag == 'CRequirementCountUpgrade' and link in view.get('hidden_upgrades', ()):
        return False
    return None


def conditions(cat, req):
    """Conditions that must hold for the button to be shown."""
    out = {}

    def add(n, value, seen=()):
        if not n or n in seen:
            return
        seen = seen + (n,)
        node = cat['node'].get(n) or {}
        ops = [v for _, v in M.ordered(node.get('ops') or {})]
        tag = node.get('tag')
        if value and tag == 'CRequirementAnd':
            for x in ops:
                add(x, True, seen)
        elif not value and tag == 'CRequirementOr':
            for x in ops:
                add(x, False, seen)
        elif tag == 'CRequirementNot' and ops:
            add(ops[0], not value, seen)
        else:
            out[n] = value
    add(show_node(cat, req), True)
    return out


def describe(cat, b):
    d = dict(b)
    abil, _, cmd = (b.get('AbilCmd') or '').partition(',')
    a = cat['abil'].get(abil)
    if a is None and abil:
        low = cat.get('_abil_lower')
        if low is None:
            low = cat['_abil_lower'] = {k.lower(): k for k in cat['abil']}
        a = cat['abil'].get(low.get(abil.lower(), ''))
    a = a or {}
    tag = a.get('tag') or ''
    d['_tag'] = tag
    info = a.get('info') or {}
    x = info.get(cmd) or {}
    if tag in M.MORPHS and cmd == 'Execute':
        ordered = [v for _, v in M.ordered(info) if v]
        x = ordered[0] if ordered else {}
    cmds = a.get('cmd') or {}
    d['_target'] = x.get('target') or ''
    req = b.get('Requirements') or x.get('req') or cmds.get(cmd) or ''
    d['_requirements'] = [r for r in (req, cmds.get('Ability')) if r]
    cond = {}
    for r in d['_requirements']:
        cond.update(conditions(cat, r))
    d['_conditions'] = cond
    ranges = {}
    for n, v in cond.items():
        c = comparison(cat, n, v)
        if c:
            key, rr = c
            ranges[key] = intersect(ranges[key], rr) if key in ranges else rr
    d['_ranges'] = ranges
    return d


def visible_for(cat, b, view, unit, card):
    access = set()
    hidden = set()
    explicit = None
    for key in ('*', unit, '%s/%d' % (unit, card)):
        cv = (view.get('cards') or {}).get(key) or {}
        if cv.get('skip'):
            return False
        hidden.update(cv.get('hidden') or [])
        if 'visible' in cv:
            explicit = set(cv['visible']) if explicit is None else explicit & set(cv['visible'])
    ns = names_of(b)
    # An explicit visibility list is the author's complete statement of what this player sees on this card.
    if explicit is not None:
        return bool(ns & explicit) and not (ns & hidden)
    if ns & hidden:
        return False
    tag, target = b.get('_tag'), b.get('_target')
    if target and tag in ('CAbilTrain', 'CAbilWarpTrain', 'CAbilBuild', 'CAbilMorph', 'CAbilMorphPlacement'):
        if target in view.get('hidden_units', ()):
            return False
    if target and tag == 'CAbilResearch' and target in view.get('hidden_upgrades', ()):
        return False
    abil = (b.get('AbilCmd') or '').partition(',')[0]
    ha = view.get('hidden_abilities', ())
    if abil and (abil in ha or b.get('AbilCmd') in ha):
        return False
    for r in b.get('_requirements', ()):
        if evaluate(cat, r, view) is False:
            return False
    return True


def manifest_players(files):
    for n in ('StarSkillForge\\manifest.json', 'VibeStarForge\\manifest.json'):
        if n in files:
            try:
                d = json.loads(decode(files[n]))
            except ValueError:
                return []
            return [str(p['id']) for p in d.get('players', []) if isinstance(p, dict) and 'id' in p and p.get('control') == 'user']
    return []


def plain(b):
    return None if not b else {k: v for k, v in b.items() if not k.startswith('_')}


def check_files(files, notes='', availability=None):
    try:
        return _check_files(files, notes, availability)
    except (ValueError, TypeError, KeyError) as ex:
        return [('FAIL', '%s command-card data or availability declaration is invalid: %s' % (RULE, ex))]


def _check_files(files, notes, availability, compact=None):
    files = {k.replace('/', '\\'): v for k, v in files.items()}
    entries, errors = [], []
    for name in sorted(files):
        n = name.replace('\\', '/').lower()
        if not n.endswith('.xml') or '/gamedata/' not in '/' + n:
            continue
        try:
            root = ET.fromstring(files[name])
        except ET.ParseError as ex:
            errors.append(('FAIL', '%s %s does not parse: %s' % (RULE, name, ex)))
            continue
        entries.extend(root)

    selected = M.stack_name(files)
    base = M.stock()[selected]
    cat = {f: dict(base[f]) for f in M.FAMILIES}
    cat['_owned'] = set()
    for e in entries:
        M.apply(cat, e)

    base_cards = stock()[selected]
    base_units = stock_data()[selected]['units']
    cards, abils, origins = {}, {}, {}
    local_units = []
    changed_layout = set()
    changed_abil = set()
    changed_req = set()
    for e in entries:
        i = e.get('id')
        if not i:
            continue
        if e.tag == 'CUnit':
            if i not in cards:
                if i in base_units:
                    src = i
                    cards[i] = copy.deepcopy(base_units[i]['cards'])
                    abils[i] = list(base_units[i]['abils'])
                    origins[i] = i
                else:
                    src = e.get('parent')
                    cards[i] = copy.deepcopy(cards.get(src, base_cards.get(src, []))) if src else []
                    abils[i] = list(abils.get(src, (base_units.get(src) or {}).get('abils', []))) if src else []
                    origins[i] = origins.get(src, src if src in base_units else None)
                local_units.append(i)
            merge_cards(cards[i], e)
            merge_abilities(abils[i], e)
            if e.findall('CardLayouts'):
                changed_layout.add(i)
        elif e.tag.startswith('CAbil'):
            changed_abil.add(i.lower())
        elif e.tag.startswith('CRequirement'):
            changed_req.add(i)

    granted = {x.lower() for x in stock_data()[selected].get('granted', [])}
    for e in entries:
        if e.tag.startswith('CBehavior'):
            for x in e.iter():
                if x.tag in ('AbilArray', 'AbilLink', 'Abil'):
                    v = x.get('Link') or x.get('value') or x.get('Abil')
                    if v:
                        granted.add(v.lower())
    dynamic_grants = False
    for n, body in files.items():
        if n.lower().endswith('.galaxy'):
            text = strip_comments(decode(body))
            for m in re.finditer(r'\bUnitAddAbility\s*\(([^;]*)\)', text):
                names = re.findall(r'"([^"]+)"', m.group(1))
                if names:
                    granted.update(x.lower() for x in names)
                else:
                    dynamic_grants = True

    def has_ability(u, b, original=False):
        if not live(b):
            return False
        if b.get('Type') != 'AbilCmd' or not b.get('AbilCmd') or is_cancel(b):
            return True
        abil = b['AbilCmd'].partition(',')[0]
        al = abil.lower()
        ul = (base_units.get(u) or {}).get('abils', []) if original else abils.get(u, (base_units.get(u) or {}).get('abils', []))
        owned = {x.lower() for x in ul if x}
        if not owned or al in owned or al in granted or dynamic_grants:
            return True
        a = cat['abil'].get(abil)
        if a is None:
            low = cat.setdefault('_abil_lower', {k.lower(): k for k in cat['abil']})
            a = cat['abil'].get(low.get(al, ''))
        # Queue, rally and construction abilities can be provided by other unit fields.
        if a is None or a.get('tag') in ('CAbilQueue', 'CAbilRally', 'CAbilBuildable', 'CAbilQueueSet'):
            return True
        if any(k in al for k in ('rally', 'queue')) or al.startswith('que'):
            return True
        return False

    decl = declarations(files, notes, availability)
    inferred, dynamic = infer_scripts(cat, files)
    views = {}
    for p, v in inferred.items():
        views[p] = {k: set(x) for k, x in v.items()}
    for p, v in decl['players'].items():
        view = views.setdefault(str(p), {})
        for k in ('hidden_units', 'hidden_abilities', 'hidden_upgrades'):
            view[k] = set(view.get(k, ())) | set(v.get(k, ()))
        view['requirements'] = dict(v.get('requirements', {}))
        view['cards'] = v.get('cards', {})
    if views and not decl['players']:
        # Script inference only names players with restrictions; the other human players still see every button.
        for p in manifest_players(files):
            views.setdefault(p, {})
        if not manifest_players(files):
            views['other players'] = {}
    if not views:
        views = {'all players': {}}

    def described(cs, ci, u, original=False):
        return [describe(cat, b) if has_ability(u, b, original) else None for b in cs]

    def affected(cs):
        for b in cs:
            if not live(b):
                continue
            abil = (b.get('AbilCmd') or '').partition(',')[0]
            if abil.lower() in changed_abil:
                return True
            if changed_req:
                d = describe(cat, b)
                for r in d['_requirements']:
                    if r in changed_req or any(n in changed_req for n in M.reachable(cat, show_node(cat, r))):
                        return True
        return False

    candidates = {u: cards[u] for u in local_units}
    has_filter = any(v for v in views.values())
    for u, cs in base_cards.items():
        if u not in candidates and any(cs):
            if (changed_abil or changed_req) and any(affected(c) for c in cs):
                candidates[u] = cs
            elif has_filter:
                candidates[u] = cs

    from checks_display_morph import exceptions
    allowed = exceptions(notes or '', 'COMMAND_CARD_OK')
    rows = list(errors)
    checked = 0
    for u in sorted(candidates):
        custom = u not in base_cards
        for ci, cs in enumerate(candidates[u]):
            bs = described(cs, ci, u)
            if not any(bs):
                continue
            players = {}
            filtered = False
            for p, view in views.items():
                skipped = any(((view.get('cards') or {}).get(k) or {}).get('skip')
                              for k in ('*', u, '%s/%d' % (u, ci)))
                if skipped:
                    continue
                idx = [i for i, b in enumerate(bs) if b and visible_for(cat, b, view, u, ci)]
                players[p] = idx
                if len(idx) != sum(1 for b in bs if b):
                    filtered = True
            origin = origins.get(u) if custom else u
            origin_cards = base_cards.get(origin, []) if origin else []
            base_cs = origin_cards[ci] if ci < len(origin_cards) else []
            origin_bs = described(base_cs, ci, origin, True) if origin else []
            if not custom:
                own_change = [plain(b) for b in bs] != [plain(b) for b in origin_bs]
                dependency_change = bool((changed_abil or changed_req) and affected(cs))
                if not (own_change or dependency_change or filtered):
                    continue
            checked += 1
            key = '%s/%d' % (u, ci)
            reason = allowed.get(key) or allowed.get(u)
            if reason:
                rows.append(('PASS', '%s %s: documented exception :: %s' % (RULE, key, reason)))
                continue
            production = any(b and b.get('_tag') in PRODUCTION for b in bs)
            if custom or u in changed_layout:
                for kind, p, msg in check_production_block(bs, players):
                    who = p if p == 'all players' else 'player/hero ' + str(p)
                    rows.append(('FAIL', '%s %s card %d, %s: %s; or document COMMAND_CARD_OK: %s :: <reason>'
                                 % (RULE, u, ci, who, msg, key)))
            distinct = len({tuple(v) for v in players.values()}) > 1
            strict = production or distinct or filtered
            # A stock layout left unchanged, where only availability changed, is reported for review.
            layout_unchanged = not custom and [plain(x) for x in cs if live(x)] == [plain(x) for x in base_cs if live(x)]
            if layout_unchanged:
                strict = False
            findings = check_card_layout(bs, players, decl['tiers'], block_layout=bool(custom or u in changed_layout))
            if compact is not None and filtered and players and not any(
                    k in ('overlap', 'invalid', 'gap', 'row-gap') for k, _, _ in findings):
                compact.add((u, ci))
            if origin_bs:
                before = check_card_layout(origin_bs, {'all players': None})
                # Stock overlaps inherited unchanged are usually alternate states or abilities of the stock unit.
                inherited_overlaps = {m for k, _, m in before if k == 'overlap'}
                before_simple = {(k, m) for k, _, m in before}
                findings = [f for f in findings
                            if not (f[0] == 'overlap' and f[2] in inherited_overlaps)
                            and not (not custom and (f[0], f[2]) in before_simple
                                    and len(players[f[1]]) == sum(1 for b in bs if b))]
            # Group identical findings for several players into one message.
            grouped = {}
            for kind, p, msg in findings:
                grouped.setdefault((kind, msg), []).append(str(p))
            for (kind, msg), ps in grouped.items():
                if kind in ('overlap', 'invalid', 'tier'):
                    level = 'FAIL'
                elif kind == 'gap':
                    level = 'FAIL' if strict else 'WARN'
                else:
                    level = 'WARN'
                who = ps[0] if ps == ['all players'] else 'player/hero ' + ', '.join(ps)
                rows.append((level, '%s %s card %d, %s: %s; or document COMMAND_CARD_OK: %s :: <reason>'
                             % (RULE, u, ci, who, msg, key)))

    if dynamic and not decl['players'] and checked:
        overlap_candidates = False
        for u in sorted(candidates):
            for cs in candidates[u]:
                seen = set()
                for b in cs:
                    if live(b) and not is_cancel(b):
                        try:
                            pos = position(b)
                        except ValueError:
                            continue
                        if pos in seen:
                            overlap_candidates = True
                        seen.add(pos)
        if overlap_candidates:
            rows.append(('WARN', '%s scripts change availability dynamically and some cards reuse button slots; declare every player\'s visible buttons '
                         'in StarSkillForge/command_cards.json or with COMMAND_CARD_HIDDEN / COMMAND_CARD_VISIBLE in the design note' % RULE))
    if compact is None:
        import checks_unit_info_panel
        rows += checks_unit_info_panel.findings(files, notes, entries, cards, cat)
        rows += checks_unit_info_panel.trait_findings(files, notes, cards)
    if not any(s in ('FAIL', 'WARN') for s, _ in rows):
        rows.append(('PASS', '%s %d command cards checked for %d player/hero view(s)' % (RULE, checked, len(views))))
    return list(dict.fromkeys(rows))


def compacted_cards(c):
    """Cards with hidden or player-specific buttons that are fully compact for every player.
    On these cards MIS-HERO-14 accepts buttons moved to close the gaps."""
    compact = set()
    try:
        _check_files(c.files, notes_for(c.path, c.files), None, compact)
    except (ValueError, TypeError, KeyError):
        return set()  # command_card_layout reports the invalid data
    return compact


def notes_for(path, files):
    """Only this build's own design brief and design notes."""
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
    for n, b in files.items():
        if n.replace('/', '\\').split('\\')[-1] in ('Design_Brief.md', 'Design_Note.md'):
            texts.append(decode(b))
    return '\n'.join(texts)


def check_map(c):
    return check_files(c.files, notes_for(c.path, c.files))


def main():
    import argparse
    from sc2forge import reader
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('path')
    ap.add_argument('--availability')
    ap.add_argument('--notes', action='append', default=[])
    a = ap.parse_args()
    files = reader.read_folder(a.path) if os.path.isdir(a.path) else reader.read_archive(a.path)
    notes = [notes_for(a.path, files)]
    for n in a.notes:
        with open(n, encoding='utf-8') as f:
            notes.append(f.read())
    av = None
    if a.availability:
        with open(a.availability, encoding='utf-8') as f:
            av = json.load(f)
    rows = check_files(files, '\n'.join(notes), av)
    for s, m in rows:
        print('%-4s %s' % (s, m))
    sys.exit(1 if any(s == 'FAIL' for s, _ in rows) else 0)


if __name__ == '__main__':
    main()
