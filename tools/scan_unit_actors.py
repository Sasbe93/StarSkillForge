#!/usr/bin/env python3
"""Rebuild tools/lib/sc2forge/data/unit_actor_events.json and data/unit_facts.json from Blizzard GameData (names and
derived facts only, no Blizzard file is copied).

unit_actor_events.json: for every stock CActorUnit, its unitName, the default template it descends from, and the
merged On-event slots whose Terms name the actor's own unit (UnitBirth.<unit>, UnitRevive.<unit>,
UnitConstruction.<unit>.Start/Finish, ...). Those events come from template tokens (##unitName##) that are resolved
on the stock actor. A custom actor parented on that stock actor inherits them RESOLVED, so without re-pointing them
it is created for the stock unit's births and never for its own unit ("Unable to create unit actor. Creating fallback
sphere unit."). Blizzard re-points them by slot (voidmulti CActorUnit CarrierInterceptorDummy parent="Carrier":
On index 0-5 Terms=...CarrierInterceptorDummy); sc2forge.custom.custom_unit does the same with these slots.

unit_facts.json: per stock CUnit the supply cost (Food), structure / worker / heroic flags, Radius, SeparationRadius,
InnerRadius, Footprint and the CAbilAttack / CAbilMove / CAbilStop ids in its merged AbilArray (for the checks
ability_slots_unique, start_forces, natural_grouping and scale_justified).

Merge rules (SC2 catalogs): layers in dependency order; a child entry starts from its parent's merged state; an array
element without index appends, index="n" edits slot n (attributes not given keep the parent's), removed="1" empties
the slot (the index stays). Tokens ##unitName## / ##id## in default="1" templates are replaced with the inheriting
concrete entry's values.

  python3 tools/scan_unit_actors.py /path/to/sc2/ref
The reference folder is required: pass it as the first argument or set the SC2_REF environment variable."""
import os, re, sys, json
def layers(ref):
    g, s = os.path.join(ref, 'gd_extra'), os.path.join(ref, 'sdt')
    # current multiplayer data (gd_extra, includes the 4.7.1 Battlecruiser abilities), then the Liberty campaign that
    # MapProject.hercules() adds; DocumentInfo order of the library: Liberty, (Liberty Campaign), Swarm, Void, VoidMulti
    # 2026-12-09 (Hollin Reach v2): the multiplayer chain is Core, Liberty, LibertyMulti, Swarm, SwarmMulti, Void, VoidMulti
    # (docs: archive-system.md, multi-mod chain); BalanceMulti is not available locally, so deep slot numbers stay
    # unverifiable against the live client and the generator re-points only the root slots 0-5 (ROOT_SLOTS).
    return [os.path.join(g, 'core.sc2mod'), os.path.join(g, 'liberty.sc2mod'), os.path.join(g, 'libertymulti.sc2mod'),
            os.path.join(s, 'campaigns', 'liberty.sc2campaign'),
            os.path.join(g, 'swarm.sc2mod'), os.path.join(g, 'swarmmulti.sc2mod'), os.path.join(g, 'void.sc2mod'), os.path.join(g, 'voidmulti.sc2mod')]
ATTR = re.compile(r'(\w+)="([^"]*)"')
def entries(path, tag):
    if not os.path.exists(path): return
    # XML comments are not data: Blizzard's Liberty ActorData keeps a commented-out 'Party time' block that gives
    # Drone/SCV/Probe AnniversaryHat attachments; reading it as live data put a hat on every Drone clone (playtest feedback)
    s = re.sub(r'<!--.*?-->', '', open(path, encoding='utf-8', errors='replace').read(), flags=re.S)
    for m in re.finditer(r'<(%s)\b([^>]*?)(/>|>(.*?)</\1>)' % tag, s, re.S):
        yield m.group(1), dict(ATTR.findall(m.group(2))), m.group(4) or ''

def merge_on(lst, body):
    for e in re.finditer(r'<On\b([^>]*?)/>', body):
        a = dict(ATTR.findall(e.group(1)))
        if 'index' in a and a['index'].isdigit():
            i = int(a['index'])
            while len(lst) <= i: lst.append(None)
            if a.get('removed') == '1': lst[i] = None
            else:
                cur = dict(lst[i] or {}); cur.update({k: v for k, v in a.items() if k in ('Terms', 'Send', 'Target')}); lst[i] = cur
        else: lst.append({k: v for k, v in a.items() if k in ('Terms', 'Send', 'Target')})

STACK_LAYERS = {   # which layers each MapProject.stack() loads (DocumentInfo); slot numbers differ per stack
    'multiplayer': lambda ref: [l for l in layers(ref) if 'campaign' not in l],
    'liberty_campaign': lambda ref: [l for l in layers(ref) if os.path.basename(l) in ('core.sc2mod', 'liberty.sc2mod', 'liberty.sc2campaign')]}
ROOT_SLOTS = 6   # slots 0-5 come from the root template; in game no error ever came from them (Hollin Reach v1/v2) and
                 # Blizzard re-points exactly these (CarrierInterceptorDummy). Deeper slots differ in the live client.

def _merge_actors(Ls):
    st = {}
    for L in Ls:
        for tag, a, body in entries(os.path.join(L, 'base.sc2data', 'GameData', 'ActorData.xml'), r'CActorUnit'):
            i = a.get('id')
            if not i: continue
            d = st.get(i)
            if d is None:
                par = a.get('parent'); pd = st.get(par, {}) if par else {}
                d = st[i] = dict(parent=par, default=a.get('default') == '1', on=[dict(x) if x else None for x in pd.get('on', [])],
                                 unitName=pd.get('unitName'), template=pd.get('template') if not pd.get('default') else par,
                                 resolved=pd.get('resolved', False))
            if a.get('unitName'): d['unitName'] = a['unitName']
            merge_on(d['on'], body)
    return st

def scan_actors(ref):
    """Per stock actor: own-unit event slots for each stack (MOD-29 fix 2026-12-09: the first scan merged the Liberty
    campaign layer into the multiplayer stack, so Queen/Bunker slots were 2-11 too high: re-pointed slots past the end
    of the real array became events with an empty Send, and the gap slots events with empty Terms and Send). An index
    edit keeps the slot's Send (merge rule above; Blizzard's CarrierInterceptorDummy re-points Terms only), so only
    slots inside the stack's real array that carry a Send are listed."""
    out = {}
    for sname, fn in STACK_LAYERS.items():
        st = _merge_actors(fn(ref))
        for i, d in st.items():
            if d['default'] or not d.get('unitName'): continue
            un = d['unitName']; ev = {}; full = {}
            for k, e in enumerate(d['on']):
                if not e or not e.get('Terms'): continue
                t = e['Terms'].replace('##unitName##', un).replace('##id##', i)
                if re.search(r'\.%s(\.|;|$|\s)' % re.escape(un), t):
                    if not e.get('Send'): continue     # never re-point a slot that has no Send of its own
                    ev[str(k)] = t
                    full[str(k)] = [e['Send'].replace('##unitName##', un).replace('##id##', i)] + ([e['Target']] if e.get('Target') else [])
            o = out.setdefault(i, dict(unitName=un, template=d['template'] or d['parent'], parent=d['parent'], events={}, n_on={}))
            o['events'][sname] = ev; o['n_on'][sname] = len(d['on']); o.setdefault('full', {})[sname] = full
    return out

def scan_units(ref):
    st = {}; cls = {}
    for L in layers(ref):
        for tag, a, body in entries(os.path.join(L, 'base.sc2data', 'GameData', 'AbilData.xml'), r'CAbil\w+'):
            if a.get('id'): cls[a['id']] = tag
    for L in layers(ref):
        for tag, a, body in entries(os.path.join(L, 'base.sc2data', 'GameData', 'UnitData.xml'), r'CUnit'):
            u = a.get('id')
            if not u: continue
            d = st.get(u)
            if d is None:
                par = a.get('parent'); pd = st.get(par, {}) if par else {}
                d = st[u] = json.loads(json.dumps(pd)); d['parent'] = par; d.setdefault('abil', [])
            for e in re.finditer(r'<AbilArray\b([^>]*?)/>', body):
                ea = dict(ATTR.findall(e.group(1))); lst = d['abil']
                if 'index' in ea and ea['index'].isdigit():
                    k = int(ea['index'])
                    while len(lst) <= k: lst.append('')
                    lst[k] = '' if ea.get('removed') == '1' else ea.get('Link', lst[k])
                elif 'Link' in ea: lst.append(ea['Link'])
            for f in ('Food', 'Radius', 'SeparationRadius', 'InnerRadius', 'Footprint', 'MinimapRadius', 'LifeMax', 'LifeArmor', 'Speed'):
                m = re.search(r'<%s value="([^"]+)"' % f, body)
                if m: d[f] = m.group(1)
            for k, v in re.findall(r'<Attributes index="(\w+)" value="(\d)"', body): d.setdefault('attr', {})[k] = v
            for k, v in re.findall(r'<FlagArray index="(\w+)" value="(\d)"', body): d.setdefault('flags', {})[k] = v
    out = {}
    for u, d in st.items():
        ab = [x for x in d.get('abil', []) if x]
        f = dict(parent=d.get('parent'), food=-float(d['Food']) if 'Food' in d else 0.0,
                 structure=d.get('attr', {}).get('Structure') == '1', worker=d.get('flags', {}).get('Worker') == '1',
                 heroic=d.get('attr', {}).get('Heroic') == '1',
                 attack=[x for x in ab if cls.get(x) == 'CAbilAttack'], move=[x for x in ab if cls.get(x) == 'CAbilMove'],
                 morph=[x for x in ab if cls.get(x) == 'CAbilMorph'])
        for k in ('Radius', 'SeparationRadius', 'InnerRadius', 'MinimapRadius', 'LifeMax', 'LifeArmor', 'Speed'):
            if k in d: f[k.lower()] = float(d[k])
        if 'Footprint' in d: f['footprint'] = d['Footprint']
        out[u] = f
    return out, sorted(k for k, v in cls.items() if v == 'CAbilAttack'), sorted(k for k, v in cls.items() if v == 'CAbilMove')

def main():
    ref = sys.argv[1] if len(sys.argv) > 1 else os.environ.get('SC2_REF')
    if not ref:
        sys.exit('Pass the SC2 reference folder as the first argument or set SC2_REF.')
    D = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'lib', 'sc2forge', 'data')
    act = scan_actors(ref)
    json.dump(dict(note='Stock CActorUnit own-unit event slots per stack (events: stack -> slot -> Terms of slots that carry a Send; n_on: merged On array length per stack; names and numbers only). Rebuild with tools/scan_unit_actors.py.',
                   actors=act), open(os.path.join(D, 'unit_actor_events.json'), 'w'), separators=(',', ':'), sort_keys=True)
    units, atk, mov = scan_units(ref)
    json.dump(dict(note='Stock CUnit facts derived from Blizzard GameData (supply, flags, radii, footprint name, attack/move ability ids). '
                        'Rebuild with tools/scan_unit_actors.py.', attack_abils=atk, move_abils=mov, units=units),
              open(os.path.join(D, 'unit_facts.json'), 'w'), separators=(',', ':'), sort_keys=True)
    for a in ('Carrier', 'Queen', 'Battlecruiser', 'UltraliskCavern', 'SensorTower'): print(a, act.get(a))
    for u in ('Battlecruiser', 'BattlecruiserHelios', 'BattlecruiserHeliosMorph', 'Queen', 'UltraliskCavern'): print(u, units.get(u))
if __name__ == '__main__': main()
