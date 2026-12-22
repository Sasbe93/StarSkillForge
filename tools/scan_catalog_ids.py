#!/usr/bin/env python3
"""Rebuild tools/lib/sc2forge/data/sc2_ids.json (catalog id strings only) from a local copy of the game data.
   python3 tools/scan_catalog_ids.py /path/to/mods   (folder holding core.sc2mod, liberty.sc2mod, ...)"""
import os, re, sys, glob, json
MODS = ['core', 'liberty', 'libertymulti', 'swarm', 'swarmmulti', 'void', 'voidmulti']
PAT = {'units': ('UnitData.xml', r'<CUnit\w*\s+id="([^"]+)"'), 'upgrades': ('UpgradeData.xml', r'<CUpgrade\w*\s+id="([^"]+)"'),
       'abilities': ('AbilData.xml', r'<CAbil\w*\s+id="([^"]+)"'), 'doodads': ('ActorData.xml', r'<CActorDoodad\w*\s+id="([^"]+)"')}
def main():
    root = sys.argv[1]; ids = {k: set() for k in PAT}
    for mod in MODS:
        for k, (f, pat) in PAT.items():
            for p in glob.glob(os.path.join(root, mod + '.sc2mod', 'base.sc2data', 'GameData', f)):
                ids[k] |= set(re.findall(pat, open(p, errors='replace').read()))
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'lib', 'sc2forge', 'data', 'sc2_ids.json')
    old = json.load(open(out)) if os.path.exists(out) else {}
    json.dump(dict(note=old.get('note', ''), **{k: sorted(v) for k, v in ids.items()}), open(out, 'w'), indent=0)
    print({k: len(v) for k, v in ids.items()})
if __name__ == '__main__': main()
