#!/usr/bin/env python3
"""The only delivery path. Runs every check (map, delivery, repository); with 0 FAIL it writes
output/delivery/<name>_delivery.zip containing the map, every test artifact declared in the brief
(MISSION_TEST_RUN and any *_TEST_RUN / *_TEST_MAP field, MIS-TEST-01), top-down render, brief,
self-review, provenance record, check report and TEST_IN_EDITOR.txt. After writing, it verifies the
ZIP contents against the declarations. Exit code 1 and no new ZIP on any FAIL.

  python3 tools/deliver.py output/<name>/<name>.SC2Map"""
import os, sys, json, re, zipfile, datetime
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

def declared_test_artifacts(d):
    """Test artifacts declared in Design_Brief.md: any *_TEST_RUN / *_TEST_MAP field whose value
    starts with a .SC2Map file name (optionally followed by ':: <purpose>'). Returns [(field, filename)]."""
    p = os.path.join(d, 'Design_Brief.md')
    if not os.path.exists(p): return []
    out = []
    for line in open(p, encoding='utf-8-sig', errors='replace'):
        m = re.match(r'^([A-Z_]*(?:_TEST_RUN|_TEST_MAP)):\s*(\S+\.SC2Map)\b', line.strip())
        if m and (m.group(1), os.path.basename(m.group(2))) not in out:
            out.append((m.group(1), os.path.basename(m.group(2))))
    return out

def verify_zip_contents(zp, expected):
    """Names from expected missing in the ZIP at zp (empty list = complete)."""
    with zipfile.ZipFile(zp) as z: names = set(z.namelist())
    return [n for n in expected if n not in names]

def main():
    if len(sys.argv) != 2: sys.exit(__doc__)
    mp = sys.argv[1]; name = os.path.basename(mp)[:-len('.SC2Map')]; d = os.path.dirname(os.path.abspath(mp))
    rows = run_all.run(mp)
    # Custom-content checks are blocking and unavoidable (MIS-CUSTOM-07): if the map
    # carries custom catalog data, every one of these checks must have run and be in
    # the delivery report - a missing check is a FAIL, never a silent skip.
    try:
        _files = reader.read_map(mp).files
        _custom = any(n.startswith('Base.SC2Data\\GameData\\') and n.endswith('.xml') for n in _files)
    except Exception:
        _custom = False
    if _custom:
        for req in ('custom_content', 'custom_unit_assets', 'imported_unit_models', 'unit_producible', 'model_reuse', 'protoss_shield_attach', 'custom_model_tav'):
            if req not in {r.get('check') for r in rows}:
                rows.append(dict(check=req, level='static', status='FAIL',
                                 msg='required custom-content check %s did not run; delivery refused '
                                     '(buildable/tech-tree, mover/projectile, wireframe, icon style, '
                                     'material, animation and quality checks are blocking, MIS-CUSTOM-07)' % req,
                                 rules=['MIS-CUSTOM-07']))
    if 'selfcontained_delivery' not in {r.get('check') for r in rows}:
        for st, msg in CSP.check(mp):
            rows.append(dict(check='selfcontained_delivery', level='structural', status=st, msg=msg, rules=['GEN-PKG-01']))
    artifacts = declared_test_artifacts(d)
    for field, fn in artifacts:
        if not os.path.exists(os.path.join(d, fn)):
            rows.append(dict(check='delivery_contents', level='structural', status='FAIL',
                             msg='declared test artifact %s (%s) not found beside the mission; it must ship inside the delivery ZIP (MIS-TEST-01)' % (fn, field),
                             rules=['MIS-TEST-01']))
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
        write_zip(tmp, mp, name, d, png, rows, artifacts)
        missing = verify_zip_contents(tmp, [name + '.SC2Map'] + [fn for _, fn in artifacts])
        print('%-4s %-20s %s' % ('FAIL' if missing else 'PASS', 'delivery_contents',
              'delivery ZIP is missing declared artifacts: %s (MIS-TEST-01)' % ', '.join(missing) if missing
              else 'delivery ZIP contains the mission and every declared test artifact: %s' % (', '.join(fn for _, fn in artifacts) or 'none declared')))
        if missing:
            print('\nDELIVERY REFUSED: declared artifacts missing from the ZIP.'); sys.exit(1)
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

def write_zip(zp, mp, name, d, png, rows, artifacts=()):
    with zipfile.ZipFile(zp, 'w', zipfile.ZIP_DEFLATED) as z:
        z.write(mp, name + '.SC2Map')
        for _, fn in artifacts: z.write(os.path.join(d, fn), fn)
        z.write(png, name + '_topdown.png')
        for f in ('Design_Brief.md', 'Self_Review.md'): z.write(os.path.join(d, f), f)
        z.write(PV.ledger_path(mp), name + '.provenance.json')
        z.writestr('checks_report.json', json.dumps(rows, indent=1))
        extra = ''.join('\nDeclared test artifact in this ZIP: %s - copy it into Maps/ too and run it as declared in Design_Brief.md. It runs automatically, black by default (the bare -spoiler command toggles sight: first use reveals, second re-hides), shows the current MainRun stage, and logs every stage PASS/FAIL incrementally to its bank file: <BankName>.SC2Bank under Documents/StarCraft II/Accounts/<account>/<region>/Banks/<author-id>/ (bank name and full log location are shown in the stage dialog).' % fn for _, fn in artifacts)
        z.writestr('TEST_IN_EDITOR.txt', TEST.format(name=name) + extra + '\n')

if __name__ == '__main__': main()
