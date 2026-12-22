#!/usr/bin/env python3
"""Rebuild tools/lib/sc2forge/data/sc2_catalog_refs.json: id strings only (no field values) of the stock catalog
entries custom content links to - models, actors, buttons, effects, behaviors, weapons, abilities, units, icon paths -
plus the names of stock units that have an energy pool. Read from a local copy of the game data (SC2GameData layout).
   python3 tools/scan_catalog_refs.py /path/to/mods   (folder holding core.sc2mod, liberty.sc2mod, ...)"""
import os, re, sys, glob, json
MODS = ['core', 'liberty', 'libertymulti', 'swarm', 'swarmmulti', 'void', 'voidmulti']
PAT = {'models': ('ModelData.xml', r'<CModel\w*\s+(?:default="1"\s+)?id="([^"]+)"'),
       'actors': ('ActorData.xml', r'<CActor\w*\s+(?:default="1"\s+)?id="([^"]+)"'),
       'buttons': ('ButtonData.xml', r'<CButton\w*\s+(?:default="1"\s+)?id="([^"]+)"'),
       'effects': ('EffectData.xml', r'<CEffect\w*\s+(?:default="1"\s+)?id="([^"]+)"'),
       'behaviors': ('BehaviorData.xml', r'<CBehavior\w*\s+(?:default="1"\s+)?id="([^"]+)"'),
       'weapons': ('WeaponData.xml', r'<CWeapon\w*\s+(?:default="1"\s+)?id="([^"]+)"'),
       'abilities': ('AbilData.xml', r'<CAbil\w*\s+(?:default="1"\s+)?id="([^"]+)"'),
       'units': ('UnitData.xml', r'<CUnit\w*\s+(?:default="1"\s+)?id="([^"]+)"')}
def main():
    root = sys.argv[1]; ids = {k: set() for k in PAT}; icons = set(); energy = set()
    for mod in MODS:
        for k, (f, pat) in PAT.items():
            for p in glob.glob(os.path.join(root, mod + '.sc2mod', 'base.sc2data', 'GameData', f)):
                s = open(p, errors='replace').read(); ids[k] |= set(re.findall(pat, s))
                icons |= {i.lower() for i in re.findall(r'(Assets\\Textures\\btn-[^"<>\s]+\.dds)', s)}
                if k == 'units':
                    for m in re.finditer(r'<CUnit\w*\s+id="([^"]+)"[^>]*>(.*?)</CUnit>', s, re.S):
                        if re.search(r'<EnergyMax value="[1-9]', m.group(2)): energy.add(m.group(1))
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'lib', 'sc2forge', 'data', 'sc2_catalog_refs.json')
    note = ('Catalog id strings only (no field values) from Blizzard GameData of Core/Liberty/Swarm/Void mods (SC2Mapster/SC2GameData '
            'layout), for check custom_content (GEN-CUSTOM-01). Rebuild with tools/scan_catalog_refs.py. energy_units: names of '
            'stock units with EnergyMax > 0. icons: lower-case btn-*.dds paths referenced by Blizzard data.')
    json.dump(dict(note=note, **{k: sorted(v) for k, v in ids.items()}, icons=sorted(icons), energy_units=sorted(energy)), open(out, 'w'), indent=0)
    print({k: len(v) for k, v in ids.items()}, 'icons', len(icons), 'energy', len(energy))
if __name__ == '__main__': main()
