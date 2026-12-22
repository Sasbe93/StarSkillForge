#!/usr/bin/env python3
"""Rebuild tools/lib/sc2forge/data/abil_arrays.json: for every stock CUnit, the ordered ability links of its merged
AbilArray (names only, no field values) as the map sees it with the generator's dependencies (Core, Liberty, Swarm,
Void, VoidMulti, then the Liberty campaign added by MapProject.hercules()). custom_unit(remove_abilities=['Name'])
turns a name into the index Blizzard's array removal needs, and check custom_content verifies it.
Merge rules (SC2 catalog arrays): an entry without index appends, index="n" replaces slot n, removed="1" empties it
(the slot keeps its number), a unit with a parent and no own AbilArray inherits the parent's list.
   python3 tools/scan_abil_arrays.py /path/to/root   (folder holding mods/ and campaigns/)
Use CURRENT multiplayer mod data: the sdt copy predates patch 4.7.1 (its Battlecruiser still has stop/attack/move instead
of BattlecruiserStop/BattlecruiserAttack/BattlecruiserMove). The 2026-12-09 rebuild used a root whose mods/ point at
ref/gd_extra/<mod>.sc2mod and whose campaigns/liberty.sc2campaign points at ref/sdt (32 units changed)."""
import os, re, sys, json
ORDER = ['mods/core.sc2mod', 'mods/liberty.sc2mod', 'mods/swarm.sc2mod', 'mods/void.sc2mod', 'mods/voidmulti.sc2mod', 'campaigns/liberty.sc2campaign']
def main():
    root = sys.argv[1]; arr = {}; parent = {}
    for d in ORDER:
        p = os.path.join(root, d, 'base.sc2data', 'GameData', 'UnitData.xml')
        if not os.path.exists(p): continue
        s = open(p, errors='replace').read()
        for m in re.finditer(r'<CUnit\b([^>]*?)(/>|>(.*?)</CUnit>)', s, re.S):
            a = dict(re.findall(r'(\w+)="([^"]*)"', m.group(1))); uid = a.get('id')
            if not uid: continue
            if uid not in arr:
                par = a.get('parent'); parent[uid] = par
                arr[uid] = list(arr.get(par, [])) if par else []
            for e in re.findall(r'<AbilArray\b([^>]*)/?>', m.group(3) or ''):
                ea = dict(re.findall(r'(\w+)="([^"]*)"', e)); lst = arr[uid]
                if 'index' in ea and ea['index'].isdigit():
                    i = int(ea['index'])
                    while len(lst) <= i: lst.append('')
                    lst[i] = '' if ea.get('removed') == '1' else ea.get('Link', lst[i])
                elif 'Link' in ea: lst.append(ea['Link'])
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'lib', 'sc2forge', 'data', 'abil_arrays.json')
    keep = {u: v for u, v in arr.items() if v}
    json.dump(dict(note='Merged stock CUnit AbilArray link order (names only), dependencies ' + ', '.join(ORDER) + '. Rebuild with tools/scan_abil_arrays.py.',
                   units=keep), open(out, 'w'), indent=0, sort_keys=True)
    print(len(keep), 'units;', {u: keep.get(u) for u in ('Battlecruiser', 'UltraliskCavern', 'Queen')})
if __name__ == '__main__': main()
