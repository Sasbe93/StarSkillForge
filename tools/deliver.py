#!/usr/bin/env python3
"""The only delivery path. Runs every check (map, delivery, repository); with 0 FAIL it writes
output/delivery/<name>_delivery.zip containing the map, top-down render, brief, self-review, provenance record,
check report and TEST_IN_EDITOR.txt. Exit code 1 and no ZIP on any FAIL.

  python3 tools/deliver.py output/<name>/<name>.SC2Map"""
import os, sys, json, zipfile, datetime
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, 'checks')); sys.path.insert(0, os.path.join(HERE, 'lib'))
import run_all
import checks_selfcontained as CSP
from sc2forge import reader, render, provenance as PV

TEST = """HOW TO TEST {name} (the build box cannot run StarCraft II; these steps are yours)
1. Copy {name}.SC2Map into Documents/StarCraft II/Maps/ and open it in the StarCraft II Editor.
   Report: does the terrain show cliffs and ramps, are units, doodads and resources visible, any error dialogs?
2. Open the Trigger editor (F6). You should see the trigger "Map Initialization" and the custom script
   "StarSkillForge Runtime". Save the map once (Ctrl+S) and test it again (Ctrl+F9) - logic must survive the save.
3. Test document (Ctrl+F9): pick each difficulty once. The AI must start gathering within seconds.
4. Listen: every transmission must be voiced with portrait and subtitle, lines one after another.
5. Play to the end on Normal; note time to first contact, time to victory, anything that breaks.
Report results, screenshots or a replay. Check report: checks_report.json. Proof levels: docs/quality-system.md.
"""

def main():
    if len(sys.argv) != 2: sys.exit(__doc__)
    mp = sys.argv[1]; name = os.path.basename(mp)[:-len('.SC2Map')]; d = os.path.dirname(os.path.abspath(mp))
    rows = run_all.run(mp)
    if 'selfcontained_delivery' not in {r.get('check') for r in rows}:
        for st, msg in CSP.check(mp):
            rows.append(dict(check='selfcontained_delivery', level='structural', status=st, msg=msg, rules=['GEN-PKG-01']))
    for r in rows: print('%-4s %-20s [%s] %s' % (r['status'], r['check'], r['level'], r['msg']))
    nf = sum(r['status'] == 'FAIL' for r in rows)
    if nf or not rows:
        print('\nDELIVERY REFUSED: %d FAIL. Fix the map (never the checks) and run again.' % nf); sys.exit(1)
    png = os.path.join(d, name + '_topdown.png'); render.render_map(reader.read_map(mp), png)
    outdir = os.path.join(HERE, '..', 'output', 'delivery'); os.makedirs(outdir, exist_ok=True)
    zp = os.path.join(outdir, name + '_delivery.zip')
    import tempfile
    fd, tmp = tempfile.mkstemp(prefix='.delivery-', suffix='.zip', dir=outdir); os.close(fd)
    try:
        write_zip(tmp, mp, name, d, png, rows)
        pkg = CSP.check(tmp)
        for st, msg in pkg: print('%-4s %-20s %s' % (st, 'selfcontained_delivery', msg))
        if not pkg or any(st == 'FAIL' for st, _ in pkg):
            print('\nDELIVERY REFUSED: the packaged ZIP is not self-contained (GEN-PKG-01).'); sys.exit(1)
        if os.path.exists(zp):
            os.chmod(tmp, os.stat(zp).st_mode & 0o777)
        else:
            mask = os.umask(0); os.umask(mask); os.chmod(tmp, 0o666 & ~mask)
        os.replace(tmp, zp)
    finally:
        if os.path.exists(tmp): os.remove(tmp)
    print('\nDELIVERED: %s (0 FAIL, %d checks). Static and structural passes only - the user must test in the editor and in game.' % (os.path.abspath(zp), len(rows)))

def write_zip(zp, mp, name, d, png, rows):
    with zipfile.ZipFile(zp, 'w', zipfile.ZIP_DEFLATED) as z:
        z.write(mp, name + '.SC2Map'); z.write(png, name + '_topdown.png')
        for f in ('Design_Brief.md', 'Self_Review.md'): z.write(os.path.join(d, f), f)
        z.write(PV.ledger_path(mp), name + '.provenance.json')
        z.writestr('checks_report.json', json.dumps(rows, indent=1))
        z.writestr('TEST_IN_EDITOR.txt', TEST.format(name=name))

if __name__ == '__main__': main()
