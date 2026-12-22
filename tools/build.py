#!/usr/bin/env python3
"""One-command build: runs a build script (which calls MapProject.build) and records the build in the provenance
record.   python3 tools/build.py output/<name>/build_<name>.py [map output path]"""
import os, sys, runpy
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, 'lib'))
from sc2forge import provenance as PV

def main():
    if len(sys.argv) < 2: sys.exit(__doc__)
    script = sys.argv[1]; sys.argv = [script] + sys.argv[2:]
    g = runpy.run_path(script, run_name='__vsf_build__')
    if 'make' not in g: sys.exit('build script must define make() returning a MapProject')
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(script)), g['make'].__module__ if False else
          os.path.basename(os.path.dirname(os.path.abspath(script))) + '.SC2Map')
    res = g['make']().build(out); PV.record_build(out, script)
    print('built %s (%s, %d files); build recorded in %s' % (res['path'], res['container'], res['files'], PV.ledger_path(out)))
    print('next: python3 tools/checks/run_all.py %s' % out)

if __name__ == '__main__': main()
