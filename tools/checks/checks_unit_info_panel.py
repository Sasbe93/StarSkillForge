#!/usr/bin/env python3
"""GEN-UI-03 and GEN-UI-04: passive abilities on the command card, temporary buff icons and displayed damage."""
import functools, gzip, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path[:0] = [p for p in (HERE, TOOLS, os.path.join(TOOLS, 'lib')) if p not in sys.path]
import checks_morph_unlocks as M
from scan_command_cards import add_info, merge_behaviors, INFO_OUT

PASSIVE_RULE = 'GEN-UI-03'
DAMAGE_RULE = 'GEN-UI-04'
DECLARE = re.compile(r'^[ \t]*(?:[-*][ \t]+)?PASSIVE_ABILITY:[ \t]*(\S+)[ \t]*::[ \t]*(\S+)[ \t]*::[ \t]*(\S+)[ \t]*$', re.M)


@functools.lru_cache(maxsize=1)
def stock_info():
    with gzip.open(INFO_OUT, 'rt', encoding='utf-8') as f:
        return json.load(f)['stacks']


def tokens(s):
    return re.sub(r'[^a-z0-9]', '', (s or '').lower())


def normalized(s):
    s = tokens(s)
    changed = True
    while changed:
        changed = False
        for suffix in ('button', 'btn', 'passive', 'behavior', 'behaviour', 'carrier'):
            if s.endswith(suffix) and len(s) > len(suffix):
                s = s[:-len(suffix)]
                changed = True
    return s


def number(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def permanent(d):
    dur = d.get('Duration', '')
    if dur in ('', None):
        return True
    n = number(dur)
    return n is not None and n <= 0


def icon(v):
    v = (v or '').replace('/', '\\').split('\\')[-1].lower()
    return '' if not v or 'btn-missing' in v else v


def load(files):
    import xml.etree.ElementTree as ET
    entries = []
    for name in sorted(files):
        n = name.replace('\\', '/').lower()
        if not n.endswith('.xml') or '/gamedata/' not in '/' + n:
            continue
        try:
            entries.extend(ET.fromstring(files[name]))
        except ET.ParseError:
            continue
    selected = M.stack_name(files)
    base = stock_info()[selected]
    store = {f: dict(base[f]) for f in ('behavior', 'effect')}
    store['weapon'] = {}
    own = set()
    units = {}
    parents = {}
    for e in entries:
        add_info(store, e, own)
        if e.tag == 'CUnit' and e.get('id'):
            u = e.get('id')
            if u not in units:
                if u in base['units']:
                    units[u] = list(base['units'][u])
                    parents[u] = None
                else:
                    p = e.get('parent')
                    units[u] = list(units.get(p, base['units'].get(p, []))) if p else []
                    parents[u] = p
            merge_behaviors(units[u], e)
    return entries, base, store, own, units, parents


def get(store, kind, name):
    return store[kind].get((name or '').lower())


def reachable_damage(store, kind, name, seen=None):
    seen = set() if seen is None else seen
    out = []
    todo = [(kind, name)]
    while todo:
        k, n = todo.pop()
        key = (k, (n or '').lower())
        if not n or key in seen:
            continue
        seen.add(key)
        d = store.get(k, {}).get(key[1])
        if not d:
            continue
        if k == 'effect' and d.get('tag') == 'CEffectDamage':
            out.append(d.get('id', n))
        for values in (d.get('links') or {}).values():
            for a, b in values:
                todo.append((a, b))
    return out


def requirements_of(cat, req):
    """Behaviour, upgrade and unit names counted by a button requirement."""
    out = set()
    if not req:
        return out
    for start in ((cat['req'].get(req) or {}).get('nodes') or {}).values():
        for n in M.reachable(cat, start):
            node = cat['node'].get(n) or {}
            link = (node.get('count') or {}).get('Link') or node.get('link')
            if link:
                out.add(link.lower())
    return out


def findings(files, notes, entries, cards, cat):
    import checks_command_cards as C
    import checks_upgrade_icons as U
    from checks_display_morph import exceptions

    _, base, store, own, units, parents = load(files)
    selected = M.stack_name(files)
    stock_units = set(base['units']) | set(C.stock_data()[selected]['units'])
    custom = [u for u in units if u not in stock_units]
    if not custom and not any(e.tag == 'CUnit' and e.findall('CardLayouts') for e in entries):
        return []

    buttons = {}
    for e in entries:
        if e.tag == 'CButton' and e.get('id'):
            for c in e.findall('Icon'):
                buttons[e.get('id').lower()] = icon(c.get('value'))

    declared = {}
    for m in DECLARE.finditer(notes or ''):
        u, ability, face = m.groups()
        declared.setdefault(u, []).append((ability, face))
    passive_ok = exceptions(notes or '', 'PASSIVE_OK')
    damage_ok = exceptions(notes or '', 'DAMAGE_DISPLAY_OK')

    hidden_helpers = set()
    for u in custom:
        flags = {}
        for e in entries:
            if e.tag == 'CUnit' and e.get('id') == u:
                for c in e.findall('FlagArray'):
                    flags[c.get('index')] = c.get('value') == '1'
        if flags.get('NoDraw') and flags.get('Unselectable'):
            hidden_helpers.add(u)

    rows = []

    def add(rule, level, u, subject, msg):
        allowed = damage_ok if rule == DAMAGE_RULE else passive_ok
        prefix = 'DAMAGE_DISPLAY_OK' if rule == DAMAGE_RULE else 'PASSIVE_OK'
        key = '%s/%s' % (u, subject)
        reason = allowed.get(key)
        if reason:
            rows.append(('PASS', '%s %s: documented exception :: %s' % (rule, key, reason)))
        else:
            rows.append((level, '%s %s: %s; or document %s: %s :: <reason>' % (rule, u, msg, prefix, key)))

    base_cards = C.stock()[selected]
    # Custom units inherit the requirement; a stock unit is checked for passive buttons the build added or changed.
    for u in units:
        if u in hidden_helpers:
            continue
        is_custom = u not in stock_units
        ancestor = u
        seen = set()
        if is_custom:
            while ancestor and ancestor not in stock_units and ancestor not in seen:
                seen.add(ancestor)
                ancestor = parents.get(ancestor)
        origin = base_cards.get(ancestor, []) if ancestor else []
        for ci, card in enumerate(cards.get(u, [])):
            for b in card:
                if not C.live(b) or b.get('Type') != 'Passive':
                    continue
                row = b.get('Row', '0')
                if str(row) == '1':
                    continue
                if not is_custom:
                    before = origin[ci] if ci < len(origin) else []
                    if b in before:
                        continue
                add(PASSIVE_RULE, 'FAIL', u, C.label(b),
                    'card %d: passive button %s is in Row %s; place passive buttons in the second row (Row="1")'
                    % (ci, C.label(b), row))

    weapons = None
    for u in custom:
        if u in hidden_helpers:
            continue
        unit_cards = cards.get(u, [])
        all_buttons = [b for card in unit_cards for b in card if C.live(b)]
        passive_buttons = [b for b in all_buttons if b.get('Type') == 'Passive']
        decls = dict(declared.get(u, []))

        attached = [b for b in units[u] if b]
        candidates = []
        for beh in dict.fromkeys(attached):
            d = get(store, 'behavior', beh)
            if not d or not permanent(d):
                continue
            local = ('behavior', beh.lower()) in own
            bicon = icon(d.get('InfoIcon'))
            hidden = bool(d.get('Hidden'))
            if local and bicon and not hidden:
                add(PASSIVE_RULE, 'FAIL', u, beh,
                    'permanent behaviour %s has no duration but shows a buff icon; set InfoFlags Hidden="1" on this carrier, '
                    'show the passive as a Type="Passive" button in Row="1", and put buff icons only on timed behaviours' % beh)
            if not local and beh not in decls:
                continue
            marked = ('passive' in beh.lower() or 'passive' in (d.get('EditorCategories') or '').lower())
            if bicon or marked or beh in decls:
                candidates.append((beh, d))

        for ability in dict.fromkeys(decls):
            if ability not in {c[0] for c in candidates}:
                candidates.append((ability, {}))

        # Custom abilities named or categorised as passive.
        for e in entries:
            if e.tag.startswith('CAbil') and e.get('id') and ('passive' in e.get('id').lower() or any(
                    c.tag == 'EditorCategories' and 'passive' in (c.get('value') or '').lower() for c in e)):
                aid = e.get('id')
                has = any(a.get('Link') == aid for ue in entries if ue.tag == 'CUnit' and ue.get('id') == u
                          for a in ue.findall('AbilArray'))
                if has and aid not in {c[0] for c in candidates}:
                    candidates.append((aid, {}))

        for beh, d in candidates:
            aliases = {normalized(beh)}
            bicon = icon(d.get('InfoIcon'))
            wanted_face = decls.get(beh)

            def matches(b):
                face = b.get('Face') or ''
                if wanted_face:
                    return face.lower() == wanted_face.lower()
                if (b.get('Behavior') or '').lower() == beh.lower():
                    return True
                if normalized(face) and normalized(face) in aliases:
                    return True
                if (b.get('AbilCmd') or '').partition(',')[0].lower() == beh.lower():
                    return True
                if bicon and buttons.get(face.lower()) == bicon:
                    return True
                return beh.lower() in requirements_of(cat, b.get('Requirements'))

            if any(matches(b) for b in passive_buttons):
                continue
            active = [C.label(b) for b in all_buttons if b.get('Type') != 'Passive' and matches(b)]
            detail = (' (button %s shows it as a non-passive button)' % ', '.join(active)) if active else ''
            hidden_helper = bool(d.get('Hidden')) and not (
                beh in decls or 'passive' in beh.lower() or 'passive' in (d.get('EditorCategories') or '').lower())
            add(PASSIVE_RULE, 'WARN' if hidden_helper else 'FAIL', u, beh,
                'passive ability %s has no matching passive command-card button%s; add LayoutButtons Type="Passive" Row="1" '
                'with Behavior="%s" or a matching Face' % (beh, detail, beh))

        damaged = {}
        for beh in dict.fromkeys(attached):
            for dmg in reachable_damage(store, 'behavior', beh):
                if ('effect', dmg.lower()) in own:
                    damaged.setdefault(dmg, beh)

        if not damaged:
            continue
        if weapons is None:
            weapons = U.Cat()
            weapons.load_stock()
            weapons.load_files(files)
        shown = set()
        for wid in U.weapons_of(weapons, u):
            if U._flag(weapons, u, 'NoDraw'):
                continue
            if weapons.option('CWeapon', wid, 'Hidden') == '1':
                continue
            display = weapons.field('CWeapon', wid, 'DisplayEffect')
            if not display:
                display = weapons.field('CWeapon', wid, 'Effect')
            if display:
                shown.add(display.lower())
                shown.update(x.lower() for x in reachable_damage(store, 'effect', display))
                if not weapons.field('CWeapon', wid, 'DisplayEffect'):
                    shown.update(x.lower() for x in reachable_damage(store, 'effect', weapons.field('CWeapon', wid, 'Effect')))
        for dmg, beh in sorted(damaged.items()):
            if dmg.lower() not in shown:
                add(DAMAGE_RULE, 'FAIL', u, dmg,
                    'behaviour %s leads to damage effect %s, but no visible weapon displays this damage; add a display-only weapon '
                    'that never fires, with DisplayEffect="%s", a matching upgrade-line icon, range, period and tooltip'
                    % (beh, dmg, dmg))
    return list(dict.fromkeys(rows))


# GEN-UI-03 traits: unit traits implemented without a passive behaviour still need a passive info button.
TRAIT_NOTE = re.compile(r'^[ \t]*(?:[-*][ \t]+)?PASSIVE_ABILITY:[ \t]*(\S+)[ \t]*::[ \t]*(\S+)[ \t]*::[ \t]*(\S+)[ \t]*$', re.M)
UPGRADE_LINES = re.compile(r'(Weapons|Armors|Attacks|Carapace|Plating)(Level[1-3])?$', re.I)


def _local_entries(files):
    import xml.etree.ElementTree as ET
    out = []
    for name in sorted(files):
        n = name.replace('\\', '/').lower()
        if not n.endswith('.xml') or '/gamedata/' not in '/' + n:
            continue
        try:
            out.extend(ET.fromstring(files[name]))
        except ET.ParseError:
            continue
    return out


def trait_findings(files, notes, cards):
    """Custom traits that are not passive behaviours: jump, timed life, periodic hidden helpers, custom upgrades."""
    import checks_command_cards as C
    from checks_display_morph import exceptions
    entries = _local_entries(files)
    stock_units = set()
    try:
        for st in C.stock_data().values():
            stock_units |= set(st['units'])
    except Exception:
        pass
    beh = {}
    units = {}
    upgrades = {}
    stock_upgrades = set()
    try:
        import checks_upgrade_icons as U
        stock_upgrades = set(json.load(gzip.open(U.TABLE, 'rt', encoding='utf-8'))['upgrades'])
    except Exception:
        pass
    local_units = []
    for e in entries:
        i = e.get('id')
        if not i:
            continue
        if e.tag.startswith('CBehavior'):
            beh[i] = e
        elif e.tag == 'CUpgrade':
            upgrades[i] = e
        elif e.tag == 'CUnit':
            units.setdefault(i, e)
            if i not in local_units:
                local_units.append(i)

    def beh_chain(b):
        out, seen = [], set()
        while b and b in beh and b not in seen:
            seen.add(b)
            out.append(beh[b])
            b = beh[b].get('parent')
        if b:
            out.append(None)
            chain_parent = b
        return out, b

    def unit_behaviors(u):
        res = []
        e = units.get(u)
        chain = []
        seen = set()
        while e is not None and e.get('id') not in seen:
            seen.add(e.get('id'))
            chain.append(e)
            p = e.get('parent')
            e = units.get(p) if p else None
        for e in reversed(chain):
            for c in e.findall('BehaviorArray'):
                if c.get('removed') == '1':
                    link = c.get('Link')
                    if c.get('index') is not None and c.get('index').isdigit() and int(c.get('index')) < len(res):
                        res[int(c.get('index'))] = ''
                    elif link:
                        res = ['' if x == link else x for x in res]
                elif c.get('Link'):
                    res.append(c.get('Link'))
        return [x for x in res if x]

    def hidden_unit(u):
        flags = {}
        e = units.get(u)
        seen = set()
        while e is not None and e.get('id') not in seen:
            seen.add(e.get('id'))
            for c in e.findall('FlagArray'):
                flags.setdefault(c.get('index'), c.get('value') == '1')
            p = e.get('parent')
            e = units.get(p) if p else None
        return flags.get('NoDraw') and flags.get('Unselectable')

    declared = {}
    for m in TRAIT_NOTE.finditer(notes or ''):
        declared.setdefault(m.group(1), {})[m.group(2)] = m.group(3)
    passive_ok = exceptions(notes or '', 'PASSIVE_OK')
    rows = []

    def report(u, trait, kind):
        key = '%s/%s' % (u, trait)
        if key in passive_ok:
            rows.append(('PASS', '%s %s: documented exception :: %s' % (PASSIVE_RULE, key, passive_ok[key])))
            return
        face = declared.get(u, {}).get(trait)
        buttons = [b for card in cards.get(u, []) for b in card if C.live(b) and b.get('Type') == 'Passive']
        names = {trait.lower()}
        if face:
            names.add(face.lower())
        for b in buttons:
            ids = {(b.get('Face') or '').lower(), (b.get('Behavior') or '').lower()}
            ids |= requirements_links(b.get('Requirements'))
            ids |= linked_traits(b)
            if ids & names or any(trait.lower() in x for x in ids if x):
                if str(b.get('Row', '0')) != '1':
                    rows.append(('FAIL', '%s %s: passive info button %s for %s %s is in Row %s; place it in the second row (Row="1")'
                                 % (PASSIVE_RULE, u, C.label(b), kind, trait, b.get('Row', '0'))))
                return
        rows.append(('FAIL', '%s %s: %s %s is a unit trait without a passive info button; add LayoutButtons Type="Passive" '
                     'Row="1" that explains it, or declare PASSIVE_ABILITY: %s :: %s :: <button Face>; or document '
                     'PASSIVE_OK: %s :: <reason>' % (PASSIVE_RULE, u, kind, trait, u, trait, key)))

    req_links = {}

    def requirements_links(req):
        return req_links.get(req, set())

    # requirement -> linked ids, from local requirement data
    nodes = {}
    reqs = {}
    for e in entries:
        if e.tag.startswith('CRequirement') and e.get('id'):
            if e.tag == 'CRequirement':
                reqs[e.get('id')] = [c.get('Link') for c in e.findall('NodeArray') if c.get('Link')]
            else:
                nodes[e.get('id')] = e
    for rid, links in reqs.items():
        found, todo = set(), list(links)
        while todo:
            n = todo.pop()
            node = nodes.get(n)
            if node is None or n in found:
                continue
            found.add(n)
            for c in node.iter():
                for k in ('Link', 'value'):
                    v = c.get(k)
                    if v and c is not node:
                        found.add(v)
                        if v in nodes:
                            todo.append(v)
            for c in node:
                if c.get('Link'):
                    found.add(c.get('Link'))
        req_links[rid] = {x.lower() for x in found}

    # Follow existing passive buttons through the behaviours, validators, requirements and effects they depend on.
    graph = {}
    reverse_links = {}
    trait_cache = {}
    linked_types = ('CBehavior', 'CValidator', 'CRequirement', 'CEffect')
    skip_attrs = {'id', 'index', 'Color', 'EditorOnly', 'EditorCategories', 'EditorComment'}
    for e in entries:
        i = (e.get('id') or '').lower()
        if not i or not e.tag.startswith(linked_types):
            continue
        links = graph.setdefault(i, set())
        for c in e.iter():
            for k, v in c.attrib.items():
                if k in skip_attrs or not v:
                    continue
                links.add(v.lower())
                if k == 'Reference':
                    links.update(part.lower() for part in v.replace(' ', ',').split(',') if part)
            if c.text and c.text.strip():
                links.add(c.text.strip().lower())
    # Reverse links: an upgrade that modifies or enables a behaviour, effect or button describes that same trait.
    upgrade_ids = {i.lower() for i in upgrades}
    for up, e in upgrades.items():
        for c in e:
            if c.tag != 'EffectArray':
                continue
            parts = [x.strip() for x in (c.get('Reference') or '').split(',')]
            targets = []
            if len(parts) >= 2:
                kind = parts[0].split()[-1] if parts[0].split() else ''
                if kind in ('Behavior', 'Effect', 'Validator', 'Requirement', 'Button', 'Ability'):
                    targets.append(parts[1])
            for t in targets:
                reverse_links.setdefault(t.lower(), set()).add(up.lower())


    def linked_traits(button):
        starts = [button.get('Behavior') or '', button.get('Face') or '', button.get('Requirements') or '',
                  (button.get('AbilCmd') or '').partition(',')[0]]
        key = tuple(x.lower() for x in starts if x)
        if key not in trait_cache:
            found, todo = set(), list(key)
            while todo:
                n = todo.pop()
                if not n or n in found:
                    continue
                found.add(n)
                found.update(reverse_links.get(n, ()))
                if n in upgrade_ids:
                    continue   # an upgrade is a terminal trait; do not spread to other traits through it
                for m in graph.get(n, ()):
                    if (m in graph or m in upgrade_ids or m in reverse_links) and m not in found:
                        todo.append(m)
            trait_cache[key] = found
        return set(trait_cache[key])

    custom = [u for u in local_units if u not in stock_units]
    for u in custom:
        if hidden_unit(u):
            continue
        for b in dict.fromkeys(unit_behaviors(u)):
            e = beh.get(b)
            if e is None:
                continue
            chain, stock_parent = beh_chain(b)
            tags = {x.tag for x in chain if x is not None}
            parents = {x.get('parent') for x in chain if x is not None} | ({stock_parent} if stock_parent else set())
            if 'CBehaviorJump' in tags or stock_parent == 'ReaperJump' or 'ReaperJump' in parents:
                report(u, b, 'jump behaviour')
                continue
            if any(p and 'TimedLife' in p for p in parents) or 'TimedLife' in b:
                report(u, b, 'timed life')
                continue
            periodic = any(c.tag == 'PeriodicEffect' and c.get('value') for x in chain if x is not None for c in x)
            hidden = any(c.tag == 'InfoFlags' and c.get('index') == 'Hidden' and c.get('value') == '1'
                         for x in chain if x is not None for c in x)
            icon = any(c.tag == 'InfoIcon' and c.get('value') for x in chain if x is not None for c in x)
            if periodic and hidden and not icon and b.startswith(tuple({u[:0]})) and e.tag == 'CBehaviorBuff':
                # permanent hidden periodic helper without an icon: an aura, trap or state trait
                dur = None
                for x in chain:
                    if x is None:
                        continue
                    for c in x.findall('Duration'):
                        dur = c.get('value')
                if dur in (None, '', '0', '-1') or (number(dur) is not None and number(dur) <= 0):
                    report(u, b, 'hidden periodic behaviour')
        for up, e in sorted(upgrades.items()):
            if UPGRADE_LINES.search(up) or up in stock_upgrades:
                continue
            affected = [c.get('value') for c in e.findall('AffectedUnitArray')]
            if u not in affected:
                continue
            refs = ' '.join(c.get('Reference') or '' for c in e.findall('EffectArray'))
            if refs and all(part.strip().endswith(',Icon') or ',Icon' in part for part in refs.split('  ') if part.strip()) and 'Icon' in refs and not re.search(r'(Amount|Speed|Life|Range|Damage)', refs):
                continue
            report(u, up, 'custom upgrade')
    return list(dict.fromkeys(rows))
