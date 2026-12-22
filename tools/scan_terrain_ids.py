#!/usr/bin/env python3
"""Scan Blizzard reference maps (unpacked folders or .SC2Map archives) and record which texture set, textures,
cliff sets and lighting each one uses. Output: tools/lib/sc2forge/data/blizzard_terrain_ids.json (names only, no
map content). Usage: python3 tools/scan_terrain_ids.py <map or folder> [...]"""
import sys, os, re, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, 'lib'))
from sc2forge import mapinfo
OUT = os.path.join(HERE, 'lib', 'sc2forge', 'data', 'blizzard_terrain_ids.json')

def read(path, name):
    if os.path.isdir(path):
        p = os.path.join(path, name); return open(p, 'rb').read() if os.path.exists(p) else None
    import mpyq
    return mpyq.MPQArchive(path).read_file(name)

def scan(path):
    x = read(path, 't3Terrain.xml')
    if not x: return None
    x = x.decode('utf8', 'replace')
    ts = re.findall(r'<textureSet i="\d+" name="([^"]+)"', x)
    tex = list(dict.fromkeys(re.findall(r'<texture i="\d+" name="([^"]+)"', x)))   # Blizzard order (layer 0 first)
    cl = re.findall(r'<cliffSet i="\d+" name="([^"]+)"', x)
    mi = read(path, 'MapInfo'); light = None
    if mi:
        try: light = mapinfo.parse(mi)['lighting']
        except Exception: light = None
    return dict(texture_sets=ts, textures=tex, cliffs=cl, lighting=light)

def main(paths):
    data = json.load(open(OUT)) if os.path.exists(OUT) else {}
    for p in paths:
        name = os.path.basename(p.rstrip('/')).replace('.SC2Map', '')
        r = scan(p)
        if r and r['texture_sets'] and not name.startswith(('Flat', 'Simple', 'Empty')): data[name] = r; print(name, r['texture_sets'], r['cliffs'], r['lighting'])
    json.dump(data, open(OUT, 'w'), indent=1, sort_keys=True)

if __name__ == '__main__': main(sys.argv[1:])
