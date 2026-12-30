#!/usr/bin/env python3
"""Rebuild tools/checks/data/stock_unit_traits.json.gz: derived stock unit Race, Attributes, PlaneArray, Structure flag
and weapon Options Melee, used by the GEN-UPGRADE-01 race and attack-type fit check. No Blizzard file is copied.

  python3 tools/scan_unit_traits.py /path/to/sc2/ref
The reference folder is required: pass it as the first argument or set the SC2_REF environment variable.

Uses the clean stock layers under <ref>/sdt (see tools/checks/data/README.md), never <ref>/gd_extra."""
import gzip, io, json, os, sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
from scan_command_cards import stock_layers

OUT = os.path.join(HERE, 'checks', 'data', 'stock_unit_traits.json.gz')


def main():
    ref = sys.argv[1] if len(sys.argv) > 1 else os.environ.get('SC2_REF')
    if not ref:
        sys.exit('Pass the SC2 reference folder as the first argument or set SC2_REF.')
    units, weapons = {}, {}
    layers = []
    for name in ('multiplayer', 'liberty_campaign'):
        for l in stock_layers(ref, name):
            if l not in layers:
                layers.append(l)
    for layer in layers:
        gd = os.path.join(layer, 'base.sc2data', 'GameData')
        for fn, store in (('UnitData.xml', units), ('WeaponData.xml', weapons)):
            p = os.path.join(gd, fn)
            if not os.path.isfile(p):
                continue
            for e in ET.parse(p).getroot():
                i = e.get('id')
                if not i or not (e.tag == 'CUnit' or e.tag.startswith('CWeapon')):
                    continue
                d = store.setdefault(i, {})
                if e.get('parent'):
                    d['p'] = e.get('parent')
                for c in e:
                    if c.tag == 'Race' and c.get('value'):
                        d['race'] = c.get('value')
                    elif c.tag == 'Attributes' and c.get('index'):
                        d.setdefault('attr', {})[c.get('index')] = c.get('value') == '1'
                    elif c.tag == 'PlaneArray' and c.get('index'):
                        d.setdefault('plane', {})[c.get('index')] = c.get('value') == '1'
                    elif c.tag == 'FlagArray' and c.get('index') == 'Structure':
                        d['structure'] = c.get('value') == '1'
                    elif c.tag == 'Options' and c.get('index') == 'Melee':
                        d['melee'] = c.get('value') == '1'
    data = {'note': 'Derived stock unit race, attributes, planes, structure flag and weapon melee option; rebuild with tools/scan_unit_traits.py.',
            'units': units, 'weapons': weapons}
    raw = json.dumps(data, separators=(',', ':'), sort_keys=True).encode()
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode='wb', mtime=0) as g:
        g.write(raw)
    open(OUT, 'wb').write(buf.getvalue())
    print('%d units, %d weapons' % (len(units), len(weapons)))


if __name__ == '__main__':
    main()
