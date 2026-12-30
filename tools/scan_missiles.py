"""Rebuild tools/checks/data/stock_missiles.json.gz: derived stock projectile links for the missile_data check. No Blizzard file is copied."""
import gzip, json, os, sys, glob
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

OUT = os.path.join(HERE, 'checks', 'data', 'stock_missiles.json.gz')
REFS = os.path.join(HERE, 'lib', 'sc2forge', 'data', 'sc2_catalog_refs.json')


def family(tag):
    for p in ('CActor', 'CModel', 'CEffect', 'CUnit', 'CAbil', 'CRequirement'):
        if tag.startswith(p):
            if p == 'CRequirement':
                return 'CRequirement' if tag == 'CRequirement' else 'CRequirementNode'
            return p
    return tag


def apply(d, e):
    for a in ('parent', 'default', 'unitName', 'effectLaunch'):
        if e.get(a) is not None:
            d[a] = e.get(a)
    for c in e:
        if c.tag in ('AmmoUnit', 'Model', 'Missile', 'PlacementModel'):
            v = c.get('value')
            if v is not None:
                d[c.tag] = v


def build(ref):
    import scan_unit_actors as S
    result = {'note': 'Derived stock projectile ids and links only. Rebuild with tools/scan_missiles.py.', 'stacks': {}}
    refs = json.load(open(REFS, encoding='utf-8'))
    for name in ('multiplayer', 'liberty_campaign'):
        layers = S.STACK_LAYERS[name](ref)
        st = {f: {} for f in ('CActor', 'CModel', 'CEffect', 'CUnit')}
        for layer in layers:
            for p in sorted(glob.glob(os.path.join(layer, 'base.sc2data', 'GameData', '*.xml'))):
                root = ET.parse(p).getroot()
                for e in root:
                    f = family(e.tag)
                    i = e.get('id')
                    if f not in st or not i:
                        continue
                    d = st[f].setdefault(i, {'tag': e.tag})
                    apply(d, e)
        # The union with the existing names-only catalog keeps ids that the other catalog already knows.
        extra = {'CActor': 'actors', 'CModel': 'models', 'CEffect': 'effects', 'CUnit': 'units'}
        for f, k in extra.items():
            for i in refs.get(k, []):
                if i not in st[f]:
                    st[f][i] = {'tag': f}
        # Keep full details only for projectile-related entries and their ancestors.
        keep = {f: set() for f in st}

        def ancestors(f, i):
            while i and i in st[f] and i not in keep[f]:
                keep[f].add(i)
                i = st[f][i].get('parent')

        for i, d in st['CActor'].items():
            if d['tag'] in ('CActorMissile', 'CActorAction'):
                ancestors('CActor', i)
                ancestors('CActor', d.get('parent'))
                if d.get('Model'):
                    ancestors('CModel', d['Model'])
        for i, d in st['CEffect'].items():
            if d['tag'] == 'CEffectLaunchMissile':
                ancestors('CEffect', i)
        for i, d in st['CModel'].items():
            if i == 'MissileFX':
                ancestors('CModel', i)
        changed = True
        while changed:
            changed = False
            for i, d in st['CModel'].items():
                if d.get('parent') in keep['CModel'] and i not in keep['CModel']:
                    keep['CModel'].add(i)
                    changed = True
        for i in list(keep['CActor']):
            d = st['CActor'][i]
            ancestors('CModel', d.get('unitName'))
            ancestors('CEffect', d.get('effectLaunch'))
        out = {}
        for f in st:
            out[f] = {i: (d if i in keep[f] else d['tag']) for i, d in st[f].items()}
        result['stacks'][name] = out
    return result


def write(path, data):
    raw = json.dumps(data, sort_keys=True, separators=(',', ':')).encode()
    with open(path, 'wb') as f:
        with gzip.GzipFile(fileobj=f, mode='wb', mtime=0) as z:
            z.write(raw)


def main():
    if len(sys.argv) != 2:
        raise SystemExit('usage: python3 tools/scan_missiles.py /path/to/sc2/ref')
    ref = sys.argv[1]
    write(OUT, build(ref))
    print(OUT, os.path.getsize(OUT))


if __name__ == '__main__':
    main()
