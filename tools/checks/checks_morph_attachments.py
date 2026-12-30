"""Check that every morph destroys the old unit actor and all actors attached to it (GEN-MORPH-05).

  python3 tools/checks/checks_morph_attachments.py MAP_OR_MOD

Checks custom and stock-overridden morphs in local data. Static only; not proof of in-game behaviour.
"""
import collections, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

DESTROY = ('Destroy', 'DestroyImmediate')


def parse(terms):
    parts = [p.strip() for p in (terms or '').split(';') if p.strip()]
    event = parts[0] if parts else ''
    cond = {}
    extra = []
    for p in parts[1:]:
        bits = p.split(None, 1)
        if bits[0] in ('MorphFrom', 'MorphTo') and len(bits) == 2:
            cond[bits[0]] = bits[1]
        else:
            extra.append(p)
    return event, cond, extra


def morph(terms):
    event, cond, extra = parse(terms)
    m = re.match(r'AbilMorph(?:Placement)?.(.+).(Start|Finish|Cancel)$', event)
    if not m:
        return None
    return m.group(1), m.group(2), cond, extra


def matches(ev, phase, abil, src, dst):
    m = morph(ev['terms'])
    if not m or m[1] != phase or m[3]:
        return False
    if m[0] not in ('*', abil):
        return False
    for key, val in (('MorphFrom', src), ('MorphTo', dst)):
        if key in m[2] and m[2][key] not in ('*', val):
            return False
    return True


def created(send, owner):
    s = (send or '').strip()
    if s == 'Create':
        return owner, False
    bits = s.split()
    if len(bits) == 2 and bits[0] == 'Create':
        return bits[1], False
    if len(bits) >= 3 and bits[0] == 'Create':
        if bits[1] in ('SoundEmitter', 'Model', 'Site', 'Sound'):
            return (bits[2], bits[1] == 'Sound') if bits[1] != 'Sound' else (None, True)
    return None, True


def findings(files, use_stock=True):
    import checks_display_morph as D
    from checks_visual_preservation import catalog

    cats_all = catalog(files)
    by = collections.defaultdict(dict)
    for (cat, tag, i), entries in cats_all.items():
        if tag.startswith('CActor'):
            fam = 'actor'
        elif tag == 'CUnit':
            fam = 'unit'
        elif tag.startswith('CAbil'):
            fam = 'abil'
        elif tag.startswith('CBehavior'):
            fam = 'behavior'
        elif tag.startswith('CEffect'):
            fam = 'effect'
        else:
            continue
        a = by[fam].setdefault(i, dict(tag=tag, attrs={}, children=[]))
        for e in entries:
            a['attrs'].update(e.attrib)
            a['children'].extend(list(e))

    stock = D.stock() if use_stock else {'stacks': {'multiplayer': {'actors': {}, 'events': [], 'abilities': {}},
                                                    'liberty_campaign': {'actors': {}, 'events': [], 'abilities': {}}}, 'units': {}}
    stack_name = 'multiplayer'
    for n, b in files.items():
        if n.replace('\\', '/').replace('\\', '/').lower() == 'documentinfo':
            doc = D.decode(b).lower().replace('\\', '/')
            if 'campaigns/liberty' in doc and 'voidmulti' not in doc:
                stack_name = 'liberty_campaign'
    stacks = [stock['stacks'][stack_name], stock['stacks']['liberty_campaign' if stack_name == 'multiplayer' else 'multiplayer']]

    actor_cache = {}

    def resolve(s, aid, unit):
        return (s or '').replace('##unitNameAlt##', unit or aid).replace('##unitName##', unit or aid).replace('##id##', aid)

    def actor(aid, seen=()):
        if aid in actor_cache:
            return actor_cache[aid]
        if aid in seen:
            return None
        loc = by['actor'].get(aid)
        base = None
        for st in stacks:
            row = st['actors'].get(aid)
            if row is not None:
                unit, default, pool, n = row
                ev = [[int(k), v[0], v[1], ''] for k, v in st['events'][pool].items()]
                # Preserve a following slot based on the actual stock array length.
                base = dict(id=aid, tag='CActorUnit', unit=unit or aid, parent=None, slots={e[0]: e[1:] for e in ev},
                            n=max([n] + [e[0] + 1 for e in ev]), hosts=[], stock=True)
                break
        if loc is None:
            out = base
        else:
            parent = loc['attrs'].get('parent')
            if parent:
                p = actor(parent, seen + (aid,)) if parent in by['actor'] or any(parent in st['actors'] for st in stacks) else None
                out = json.loads(json.dumps(p)) if p else dict(id=aid, tag=loc['tag'], unit='', parent=parent, slots={}, n=0, hosts=[], stock=False)
                out['slots'] = {int(k): v for k, v in out['slots'].items()}
                if p and p.get('stock'):
                    for e in out['slots'].values():
                        e[0] = resolve(e[0], parent, p['unit'])
            elif base:
                out = json.loads(json.dumps(base))
                out['slots'] = {int(k): v for k, v in out['slots'].items()}
            else:
                out = dict(id=aid, tag=loc['tag'], unit='', parent=None, slots={}, n=0, hosts=[], stock=False)
            out.update(id=aid, tag=loc['tag'], parent=parent or out.get('parent'))
            if loc['attrs'].get('unitName'):
                out['unit'] = loc['attrs']['unitName']
            if loc['tag'] == 'CActorUnit' and not out.get('unit'):
                out['unit'] = aid
            for c in loc['children']:
                if c.tag == 'Host':
                    out['hosts'].append(c.get('Subject', ''))
                if c.tag != 'On':
                    continue
                idx = c.get('index')
                if idx is not None and idx.isdigit():
                    k = int(idx)
                    out['n'] = max(out['n'], k + 1)
                else:
                    k = out['n']
                    out['n'] += 1
                if c.get('removed') == '1':
                    out['slots'].pop(k, None)
                    continue
                e = list(out['slots'].get(k, ['', '', '']))
                for j, attr in enumerate(('Terms', 'Send', 'Target')):
                    if c.get(attr) is not None:
                        e[j] = c.attrib[attr]
                out['slots'][k] = e
        if out is not None:
            out['events'] = [dict(owner=aid, terms=resolve(e[0], aid, out.get('unit')), send=resolve(e[1], aid, out.get('unit')),
                                  target=e[2]) for k, e in sorted(out['slots'].items())]
        actor_cache[aid] = out
        return out

    def unit_lineage(u):
        out, seen = [], set()
        x = u
        while x and x not in seen:
            seen.add(x)
            out.append(x)
            loc = by['unit'].get(x)
            if loc and loc['attrs'].get('parent'):
                x = loc['attrs']['parent']
            else:
                x = (stock['units'].get(x) or {}).get('parent')
        return list(reversed(out))

    def unit_links(u, field):
        vals = {}
        line = unit_lineage(u)
        # Stock unit facts provide inherited morph abilities.
        if field == 'AbilArray':
            for x in line:
                su = stock['units'].get(x)
                if su and (x == u or x not in by['unit']):
                    for ab in su.get('morph', []):
                        vals[ab] = True
        for x in line:
            loc = by['unit'].get(x)
            if not loc:
                continue
            for c in loc['children']:
                if c.tag == field:
                    link = c.get('Link')
                    if link:
                        vals[link] = c.get('removed') != '1'
        return {k for k, v in vals.items() if v}

    def ability_targets(ab):
        d = None
        chain, x, seen = [], ab, set()
        root = ab
        while x in by['abil'] and x not in seen:
            seen.add(x)
            chain.append(x)
            root = x
            x = by['abil'][x]['attrs'].get('parent')
        if x:
            root = x
        for st in stacks:
            if root in st['abilities']:
                d = st['abilities'][root]
                break
        targets = {}
        if d and d.get('tag') in ('CAbilMorph', 'CAbilMorphPlacement'):
            for j, info in enumerate(d.get('info', [])):
                if len(info) >= 3 and info[2]:
                    targets[str(info[1] if info[1] is not None else j)] = info[2]
        for x in reversed(chain):
            a = by['abil'][x]
            if a['tag'] not in ('CAbilMorph', 'CAbilMorphPlacement'):
                continue
            for c in a['children']:
                if c.tag == 'InfoArray':
                    key = c.get('index')
                    if key is None:
                        key = str(len(targets))
                    u = c.get('Unit')
                    if c.get('removed') == '1':
                        targets.pop(key, None)
                    elif u:
                        targets[key] = u
        return set(targets.values())

    local_actors = set(by['actor'])
    # Include stock actors only when related local data exists; resolve lazily below.
    unit_actors = collections.defaultdict(list)
    for aid in sorted(local_actors):
        a = actor(aid)
        if a and a['tag'] == 'CActorUnit':
            unit_actors[a['unit'] or aid].append(aid)
    for st in stacks:
        for aid, row in st['actors'].items():
            if aid not in local_actors and not row[1]:
                unit_actors[row[0] or aid].append(aid)

    # Build global event index for local actors and relevant unit actors.
    relevant_units = set(by['unit'])
    for aid in local_actors:
        a = actor(aid)
        if a and a['tag'] == 'CActorUnit':
            relevant_units.add(a['unit'] or aid)
    for u, su in stock['units'].items():
        if any(ab in by['abil'] for ab in su.get('morph', [])):
            relevant_units.add(u)

    full_stock = None
    def stock_attachment_events(aid):
        nonlocal full_stock
        if full_stock is None:
            full_stock = {}
            if use_stock:
                p = os.path.join(HERE, '..', 'lib', 'sc2forge', 'data', 'unit_actor_events.json')
                try:
                    with open(p, encoding='utf-8') as f:
                        full_stock = json.load(f)['actors']
                except (OSError, ValueError, KeyError):
                    pass
        d = full_stock.get(aid, {})
        terms = d.get('events', {}).get(stack_name, {})
        out = []
        for k, val in d.get('full', {}).get(stack_name, {}).items():
            if k in terms and val:
                out.append(dict(owner=aid, terms=terms[k], send=val[0], target=val[1] if len(val) > 1 else ''))
        return out

    events_cache = {}
    def ev(aid):
        if aid in events_cache:
            return events_cache[aid]
        a = actor(aid)
        es = list(a['events']) if a else []
        if a:
            if any(aid in st['actors'] for st in stacks) and not (by['actor'].get(aid, {}).get('attrs', {}).get('parent')):
                existing = {(e['terms'], e['send'], e['target']) for e in es}
                # Stock derived data for morph checks stores morph creation/destruction only.
                for e in stock_attachment_events(aid):
                    key = (e['terms'], e['send'], e['target'])
                    if key not in existing:
                        es.append(e)
                        existing.add(key)
        events_cache[aid] = es
        return es

    out = []

    def add(status, msg):
        row = (status, 'GEN-MORPH-05 ' + msg)
        if row not in out:
            out.append(row)

    local_events = [e for aid in sorted(local_actors) for e in ev(aid)]

    for src in sorted(relevant_units):
        abilities = unit_links(src, 'AbilArray')
        for ab in sorted(abilities):
            for dst in sorted(ability_targets(ab)):
                if dst == src or dst.startswith('##'):
                    continue
                sources = list(dict.fromkeys(unit_actors.get(src, [])))
                targets = list(dict.fromkeys(unit_actors.get(dst, [])))
                if not sources:
                    continue

                # Behaviours carried by or periodically applied by the source unit.
                reach = set(unit_links(src, 'BehaviorArray'))
                todo = list(reach)
                while todo:
                    x = todo.pop()
                    for fam in ('behavior', 'effect'):
                        ent = by[fam].get(x)
                        if ent:
                            for c in ent['children']:
                                for sub in c.iter():
                                    for val in sub.attrib.values():
                                        if (val in by['behavior'] or val in by['effect']) and val not in reach:
                                            reach.add(val)
                                            todo.append(val)
                behaviors = {x for x in reach if x in by['behavior']} | set(unit_links(src, 'BehaviorArray'))

                stock_units = stock['units']

                def actor_changed(aid):
                    loc = by['actor'].get(aid)
                    if not loc:
                        return False
                    if not any(aid in st['actors'] for st in stacks):
                        return True
                    return any(c.tag == 'On' for c in loc['children'])

                def unit_changed(u):
                    loc = by['unit'].get(u)
                    if not loc:
                        return False
                    if u not in stock_units:
                        return True
                    return any(c.tag in ('AbilArray', 'BehaviorArray') for c in loc['children'])

                affected = (unit_changed(src) or unit_changed(dst) or ab in by['abil'] or
                            any(actor_changed(x) for x in sources + targets) or
                            any(bname in by['behavior'] for bname in behaviors))
                if not affected:
                    # A stock behaviour can still be given a new local attachment actor.
                    affected = any(e['send'].startswith('Create') and e['terms'].startswith('AbilMorph.')
                                   for e in local_events if src in e['terms'])
                if not affected:
                    continue

                label = '%s -> %s (%s)' % (src, dst, ab)
                universe = list(local_events)
                seen_ev = {(e['owner'], e['terms'], e['send'], e['target']) for e in universe}
                for aid in sources + targets:
                    for e in ev(aid):
                        key = (e['owner'], e['terms'], e['send'], e['target'])
                        if key not in seen_ev:
                            universe.append(e)
                            seen_ev.add(key)

                def target_of(e):
                    t = (e.get('target') or '').strip()
                    if not t:
                        return e['owner']
                    if t == '::Main':
                        return None
                    return t

                def action(e):
                    return (e['send'] or '').split(' ')[0]

                def destroyed(victim, phase):
                    es = universe + (ev(victim) if victim not in local_actors else [])
                    for e in es:
                        if not matches(e, phase, ab, src, dst):
                            continue
                        if target_of(e) == victim and action(e) in DESTROY:
                            return True
                        a = actor(victim)
                        if a and a['tag'] in ('CActorSound', 'CActorSoundEmitter') and target_of(e) == victim and action(e) in ('Stop', 'StopSound'):
                            return True
                    return False

                def hidden(victim, phase):
                    for e in universe + ev(victim):
                        if matches(e, phase, ab, src, dst) and target_of(e) == victim:
                            from checks_visual_preservation import fade_value
                            v = fade_value(e['send'])
                            if v is not None and v < 1:
                                return True
                    return False

                for old in sources:
                    attachments = {}  # actor -> created during this morph's start

                    def keep(c, transient=False):
                        if not c or c == old:
                            return
                        a = actor(c)
                        if a and a['tag'] == 'CActorUnit':
                            return
                        attachments[c] = attachments.get(c, False) or transient

                    def creation(e, owner):
                        c, one_shot = created(e['send'], owner)
                        return None if one_shot else c

                    def trigger_allowed(e):
                        if e['terms'].startswith(('UnitDeath', 'ActorDeath', 'UnitRevive')):
                            return False
                        m = morph(e['terms'])
                        if m:
                            if m[1] == 'Cancel':
                                return False
                            if m[2].get('MorphFrom') not in (None, '*', src):
                                return False
                            if m[1] == 'Finish':
                                return False
                        return True

                    for e in ev(old):
                        c = creation(e, old)
                        if c and c != old and trigger_allowed(e):
                            event = parse(e['terms'])[0]
                            # One-shot attack effects and construction visuals have their own lifetime.
                            if event.startswith(('WeaponStart.', 'Weapon.', 'UnitConstruction.', 'Effect.', 'UnitBirth.')):
                                continue
                            m = morph(e['terms'])
                            keep(c, bool(m and m[1] == 'Start'))

                    # Behaviour- and ability-created additions, including actors that create themselves.
                    scan = universe + [e for aid in list(attachments) if aid not in local_actors for e in ev(aid)]
                    for e in scan:
                        if e['owner'] in targets and e['owner'] != old:
                            continue
                        event = parse(e['terms'])[0]
                        bm = re.match(r'Behavior.(.+).(On|Change|Initial|Added)$', event)
                        am = re.match(r'Abilw*.(.+).(Start|Execute|Finish|Use|ChannelStart|EffectStart)$', event)
                        linked = bool(bm and bm.group(1) in behaviors)
                        if am and (am.group(1) in abilities) and not event.startswith('AbilMorph'):
                            linked = True
                        if event.startswith('AbilMorph') and am:
                            # Morph-start creations are collected from the source actor above.
                            m = morph(e['terms'])
                            linked = bool(m and m[1] == 'Start' and m[0] in ('*', ab) and
                                          m[2].get('MorphFrom') == src)
                        if not linked:
                            continue
                        if e['owner'] not in (old,) and e['owner'] in {x for xs in unit_actors.values() for x in xs}:
                            # Another unit's actor event only affects that unit.
                            continue
                        c = creation(e, e['owner'])
                        if c:
                            a = actor(c)
                            if a is None or a['tag'] != 'CActorUnit':
                                m = morph(e['terms'])
                                keep(c, bool(m and m[1] == 'Start'))

                    # Nested additions created by an attachment.
                    queue = list(attachments)
                    seen_nested = set(queue)
                    while queue:
                        parent = queue.pop(0)
                        for e in ev(parent):
                            if parse(e['terms'])[0] == 'ActorCreation':
                                c = creation(e, parent)
                                if c and c != parent and c not in seen_nested:
                                    seen_nested.add(c)
                                    keep(c, attachments[parent])
                                    queue.append(c)

                    old_at_start = destroyed(old, 'Start')
                    old_destroyed = destroyed(old, 'Finish') or old_at_start
                    shared = old in targets or (not targets and not old_destroyed)
                    if not old_destroyed:
                        if shared:
                            add('WARN', '%s: no separate target actor destroys or replaces %s; verify that the old model is replaced and every old attachment is destroyed'
                                % (label, old))
                        else:
                            suffix = '; hiding with opacity or visibility is not enough' if hidden(old, 'Finish') or hidden(old, 'Start') else ''
                            add('FAIL', '%s: old actor %s is not destroyed on morph finish%s' % (label, old, suffix))

                    for c in sorted(attachments):
                        early = destroyed(c, 'Start') and not attachments[c]
                        if not destroyed(c, 'Finish') and not early:
                            add('FAIL', '%s: attachment %s of %s is not destroyed on morph finish; add an explicit Destroy and recreate it on the new actor if still needed'
                                % (label, c, old))

                        if attachments[c] and not destroyed(c, 'Cancel'):
                            add('FAIL', '%s: transition attachment %s is not destroyed when the morph is cancelled' % (label, c))

                    # Cancelling must leave the source visible.
                    removed_on_start = destroyed(old, 'Start') or hidden(old, 'Start')
                    removed_attach = [c for c in attachments if not attachments[c] and
                                      (destroyed(c, 'Start') or hidden(c, 'Start'))]
                    for victim in ([old] if removed_on_start else []) + removed_attach:
                        restored = False
                        for e in universe + ev(victim):
                            if not matches(e, 'Cancel', ab, src, dst):
                                continue
                            c, _ = created(e['send'], e['owner'])
                            if victim in (c, target_of(e)) or (target_of(e) is None and e['owner'] == victim):
                                from checks_visual_preservation import fade_value
                                v = fade_value(e['send'])
                                if c == victim or (v is not None and v >= 1):
                                    restored = True
                        if not restored:
                            add('FAIL', '%s: %s is removed or hidden on morph start and is not restored on cancel' % (label, victim))
    return out


def register():
    from checks import check

    @check('morph_attachment_cleanup', ['GEN-MORPH-05'], 'static', kinds=('mission', 'ladder', 'mod'))
    def morph_attachment_cleanup(c):
        """Every custom or overridden morph destroys the old actor and its attached actors."""
        try:
            rows = findings(c.files)
        except ValueError as e:
            rows = [('FAIL', 'GEN-MORPH-05 ' + str(e))]
        return rows or [('PASS', 'all custom or overridden morphs destroy the old actors and their attachments')]


if __name__ == '__main__':
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    from checks_visual_preservation import load
    rows = findings(load(sys.argv[1]))
    for st, msg in rows:
        print(st, msg)
    if not rows:
        print('PASS')
    sys.exit(1 if any(st == 'FAIL' for st, _ in rows) else 0)
