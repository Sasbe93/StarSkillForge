#!/usr/bin/env python3
"""Extract range-indicator facts from the multiplayer dependency chain (names and flags only, no game files).

  python3 tools/scan_range_indicators.py <ref directory containing gd_extra>
"""
import copy, glob, gzip, json, os, re, sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'checks'))
import checks_range_indicators as R

LAYERS = ['core', 'liberty', 'libertymulti', 'swarm', 'swarmmulti', 'void', 'voidmulti']


def catalog_path(ref, layer, kind):
    base = os.path.join(ref, 'gd_extra', layer + '.sc2mod')
    for root, _, files in os.walk(base):
        for f in files:
            if f.lower() == kind.lower() + '.xml' and os.path.basename(root).lower() == 'gamedata':
                return os.path.join(root, f)
    return None


def scan(ref):
    actors, units, models = {}, {}, {}
    for layer in LAYERS:
        for kind in ('ActorData', 'UnitData', 'ModelData'):
            p = catalog_path(ref, layer, kind)
            if not p:
                raise SystemExit('missing %s in %s' % (kind, layer))
            target = {'ActorData': actors, 'UnitData': units, 'ModelData': models}[kind]
            R.add_entries(target, ET.parse(p).getroot())
    initial = {}
    # Placement assignments are stored separately so condensing unrelated actors cannot lose them.
    placement_bindings = {}
    for k, a in sorted(actors.items()):
        for t, d in a['ops']:
            if t in R.PLACEMENT_FIELDS:
                placement_bindings.setdefault(k, {})[t] = None if R.truth(d.get('removed')) else d.get('value')
    # Identify indicators from the complete stock catalog.
    res = R.Resolver(actors, units, models)
    indicators = {k for k in actors if not k.startswith('@') and res.is_indicator(k)}
    keep = set(indicators) | {'@CActor', '@CActorRange', '@CActorSplat', 'PlacementModel', 'PlaceholderModel', 'CursorSplat'}

    def add_chain(k):
        seen = set()
        while k and k in actors and k not in seen:
            seen.add(k)
            keep.add(k)
            k = actors[k].get('parent')

    for k in list(keep):
        add_chain(k)
    for k, a in actors.items():
        if res.is_placement_host(k):
            add_chain(k)
        for t, d in a['ops']:
            if t in ('On', 'Remove'):
                target = R.created_by(d)
                if target in indicators:
                    add_chain(k)
    # Include default classes and every ancestor: indexed events merge across the whole chain.
    for k in list(keep):
        keep.update(res.chain(k))
    full_actors = set(keep)
    # Keep every stock actor's ancestry so a custom indicator parented on a generic actor resolves.
    keep.update(actors)
    compact = {}
    for k in sorted(keep):
        a = copy.deepcopy(actors[k])
        full = k in full_actors
        ops = []
        for t, d in a['ops']:
            # Relevant chains retain every event because later indexed edits merge with earlier ones.
            if t in ('On', 'Remove') and not full:
                if t == 'On':
                    d = {q: v for q, v in d.items() if q == 'index'}
                else:
                    continue
            ops.append([t, d])
        a['ops'] = ops
        if not full:
            # Unrelated actors only need their ancestry and visibility/model facts.
            if not any(t in ('Filter', 'VisibleTo', 'RangeFlags', 'Model', 'Icon') for t, d in ops):
                a.pop('ops')
        compact[k] = a

    triggers = set()
    for k in indicators:
        for ev in res.resolve(k)['events']:
            m = re.match(r'Behavior\.([^.]+)\.On$', ev.get('Terms', '').split(';')[0].strip())
            if m:
                triggers.add(m.group(1))

    # Units that carry an indicator-creating behavior, including their parent chain.
    keep_units = set()
    def walk(k):
        seen = set()
        while k and k in units and k not in seen:
            seen.add(k)
            yield k
            k = units[k].get('parent')
    for k in units:
        ch = list(walk(k))
        bs = R.unit_behaviors(ch, units)
        if set(b for b in bs if b) & triggers:
            keep_units.update(ch)
    unit_out = {k: units[k] for k in sorted(keep_units)}

    used_models = set()
    for k in indicators:
        for m in res.resolve(k)['models']:
            used_models.add(m)
    model_out = {}
    for m in models:
        if R.name_is_indicator(m):
            # Only models actually used by splat or model indicators.
            if m in used_models:
                model_out[m] = models[m]
    for m in used_models:
        if m in models and m in model_out:
            par = models[m].get('parent')
            if par and par in models and R.name_is_indicator(par):
                model_out[par] = models[par]
    return dict(layers=LAYERS, actors=compact, units=unit_out, models=model_out, indicators=sorted(indicators),
                placement_bindings=placement_bindings)


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    data = scan(sys.argv[1])
    out = R.DATA_PATH
    raw = json.dumps(data, sort_keys=True, separators=(',', ':')).encode()
    with open(out, 'wb') as f:
        with gzip.GzipFile(fileobj=f, mode='wb', mtime=0) as z:
            z.write(raw)
    print('%s: %d indicators, %d actors, %d units' % (out, len(data['indicators']), len(data['actors']), len(data['units'])))
