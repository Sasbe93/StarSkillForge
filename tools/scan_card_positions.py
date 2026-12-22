#!/usr/bin/env python3
"""Rebuild tools/lib/sc2forge/data/card_positions.json: the command-card position (Row, Column) of every button face, as
Blizzard places it (names and numbers only, nothing copied).

'heroes': faces on the cards of Heroic units in the Blizzard campaign data (Liberty/Swarm/Void campaigns; e.g. K5Kerrigan
BurrowDown at Row 2 Column 4). 'base': faces on the cards of the Liberty base mod (Queen Transfusion 2,2, BurrowDown 2,4).
The multiplayer mod VoidMulti moves Zerg BurrowDown to Column 3 (mixed burrowed/unburrowed selections); campaign heroes keep
Column 4, which is what Sasbe expects (Hollin Reach v2 feedback 'x=3 statt x=4'). Check card_positions compares every
custom hero button with 'heroes' first, then 'base'.
  python3 tools/scan_card_positions.py /workspace/starcraft2/ref"""
import os, re, sys, json, collections
def scan(paths, heroic_only):
    pos = collections.defaultdict(collections.Counter)
    for p in paths:
        if not os.path.exists(p): continue
        s = open(p, encoding='utf-8', errors='replace').read()
        for m in re.finditer(r'<CUnit\b([^>]*?)>(.*?)</CUnit>', s, re.S):
            body = m.group(2)
            if heroic_only and 'index="Heroic" value="1"' not in body: continue
            for b in re.finditer(r'<LayoutButtons\b([^>]*)/>', body):
                a = dict(re.findall(r'(\w+)="([^"]*)"', b.group(1)))
                if 'Face' in a and 'Row' in a and 'Column' in a: pos[a['Face']][(int(a['Row']), int(a['Column']))] += 1
    return {f: list(c.most_common(1)[0][0]) for f, c in pos.items()}
def main():
    ref = sys.argv[1] if len(sys.argv) > 1 else '/workspace/starcraft2/ref'
    camp = [os.path.join(ref, 'sdt', 'campaigns', c, 'base.sc2data', 'GameData', 'UnitData.xml') for c in ('liberty.sc2campaign', 'swarm.sc2campaign', 'void.sc2campaign')]
    base = [os.path.join(ref, 'gd_extra', 'liberty.sc2mod', 'base.sc2data', 'GameData', 'UnitData.xml')]
    out = dict(note='Command-card positions [row, column] per button face: heroes = Heroic units of the Blizzard campaigns, base = Liberty base mod. Rebuild with tools/scan_card_positions.py.',
               heroes=scan(camp, True), base=scan(base, False))
    json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'lib', 'sc2forge', 'data', 'card_positions.json'), 'w'), indent=0, sort_keys=True)
    for f in ('BurrowDown', 'BurrowUp', 'Transfusion', 'Move', 'Attack', 'BuildCreepTumor'): print(f, out['heroes'].get(f), out['base'].get(f))
if __name__ == '__main__': main()
