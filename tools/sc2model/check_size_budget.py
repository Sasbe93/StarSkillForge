#!/usr/bin/env python3
"""Report the size of an SC2 map or mod and warn when it exceeds a configurable size budget (GEN-MODELSIZE-03).

  python3 tools/sc2model/check_size_budget.py MAP.SC2Map|MOD.SC2Mod [MORE ...] [--budget-mb 30] [--dep DEP.SC2Mod ...]

Prints the archive size on disk, the imported asset files (.m3, .m3a, .dds, .tga, .ogg, .wav and files under Assets\\)
sorted by uncompressed size, and the total with --dep dependencies. WARN when the archive (plus dependencies) is above
the budget; exit code 0 unless a file cannot be read (2). Warning only: it never fails a delivery and changes no other check.
Static size information only; it does not prove that publishing or downloading on Battle.net works.
"""
import argparse, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'lib'))
from sc2forge import reader

ASSET_EXT = ('.m3', '.m3a', '.dds', '.tga', '.ogg', '.wav')
MB = 1024 * 1024

def is_asset(name):
    n = name.replace('/', '\\').lower()
    if n in ('minimap.tga',): return False
    return n.startswith('assets' + chr(92)) or n.endswith(ASSET_EXT)

def measure(path):
    size = os.path.getsize(path) if os.path.isfile(path) else sum(
        os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(path) for f in fs)
    files = reader.read_map(path).files
    assets = sorted(((len(v), k) for k, v in files.items() if is_asset(k)), reverse=True)
    return size, assets

def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('docs', nargs='+')
    ap.add_argument('--budget-mb', type=float, default=30.0, help='warning threshold per published document incl. --dep (default 30)')
    ap.add_argument('--dep', action='append', default=[], help='dependency mod that players download with the map (repeatable)')
    ap.add_argument('--top', type=int, default=10, help='number of largest imported files to list')
    a = ap.parse_args()
    rc = 0
    for p in a.docs:
        try:
            size, assets = measure(p)
            deps = [(d, measure(d)[0]) for d in a.dep]
        except Exception as e:
            print('ERROR %s: %s' % (p, e)); rc = 2; continue
        total = size + sum(s for _, s in deps)
        print('%s: %.2f MB on disk' % (p, size / MB))
        for d, s in deps: print('  dependency %s: %.2f MB' % (d, s / MB))
        if deps: print('  total with dependencies: %.2f MB' % (total / MB))
        if assets:
            print('  imported assets: %d files, %.2f MB uncompressed; largest:' % (len(assets), sum(s for s, _ in assets) / MB))
            for s, k in assets[:a.top]: print('    %8.2f MB  %s' % (s / MB, k))
        else:
            print('  imported assets: none')
        if total > a.budget_mb * MB:
            print('  WARN size budget: %.2f MB > %.2f MB (GEN-MODELSIZE-03/04); tell the user and propose savings (docs/knowledge/sc2-custom-model-size-budget.md)' % (total / MB, a.budget_mb))
        else:
            print('  OK within size budget %.2f MB (%.0f%% used)' % (a.budget_mb, 100.0 * total / (a.budget_mb * MB)))
    sys.exit(rc)

if __name__ == '__main__':
    main()
