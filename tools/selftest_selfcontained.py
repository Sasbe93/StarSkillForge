#!/usr/bin/env python3
"""Selftest for GEN-PKG-01: delivered maps must be self-contained."""
import contextlib, importlib.util, io, os, struct, sys, tempfile, zipfile
from unittest import mock

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path[:0] = [os.path.join(ROOT, 'tools', 'checks'), os.path.join(ROOT, 'tools', 'lib')]
import checks_selfcontained as C
from sc2forge import components, mpq, reader

STOCK = list(components.DEPENDENCIES)
CAMPAIGN = [STOCK[0], components.LIBERTY_CAMPAIGN,
            'bnet:Liberty Story (Campaign)/0.0/999,file:Campaigns/LibertyStory.SC2Campaign']
CUSTOM = 'file:Mods/CustomContent.SC2Mod'


def map_bytes(tmp, info=STOCK, header=None):
    header = info if header is None else header
    p = os.path.join(tmp, 'Example.SC2Map')
    mpq.write(p, {'DocumentInfo': components.document_info(info),
                  'DocumentHeader': components.document_header({'DocInfo/Name': 'Example'}, header),
                  'MapScript.galaxy': b'include "TriggerLibs/NativeLib"\n'})
    with open(p, 'rb') as fh:
        return fh.read()


def zipped(entries):
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w') as z:
        for n, data in entries.items():
            z.writestr(n, data)
    return b.getvalue()


def add_header_dependency(b, dep):
    count = struct.unpack_from('<I', b, 44)[0]
    pos = 48
    for _ in range(count):
        pos = b.index(b'\0', pos) + 1
    return b[:44] + struct.pack('<I', count + 1) + b[48:pos] + dep.encode() + b'\0' + b[pos:]


def mutations(c, sub, rewrite):
    def broken():
        rewrite(os.path.join(c, 'DocumentInfo'),
                lambda t: t.replace('</Dependencies>', '<Value>%s</Value></Dependencies>' % CUSTOM, 1))
        p = os.path.join(c, 'DocumentHeader')
        with open(p, 'rb') as fh:
            b = fh.read()
        with open(p, 'wb') as fh:
            fh.write(add_header_dependency(b, CUSTOM))
    return {'delivered map depends on a separate local mod': ('selfcontained_delivery', broken)}


def run_tests(ok):
    failed = lambda rows: any(s == 'FAIL' for s, _ in rows)
    zcheck = lambda entries: C.check_zip_bytes(zipped(entries), 'delivery.zip')
    with tempfile.TemporaryDirectory() as tmp:
        good = map_bytes(tmp)
        rows = zcheck({'Example.SC2Map': good})
        ok(not failed(rows), 'GEN-PKG-01 positive fixture: self-contained map ZIP passes (%s)' % rows)
        bad = map_bytes(tmp, STOCK + [CUSTOM])
        ok(failed(zcheck({'Example.SC2Map': bad, 'Mods/CustomContent.SC2Mod': b'mod'})),
           'GEN-PKG-01 negative fixture: thin map with a separate mod fails')
        ok(not failed(zcheck({'Maps/Example.SC2Map': map_bytes(tmp, CAMPAIGN)})), 'GEN-PKG-01 Blizzard campaign dependencies pass')
        ok(failed(zcheck({'Example.SC2Map': good, 'CustomContent.SC2MOD': b'mod'})), 'GEN-PKG-01 mod at ZIP root fails regardless of case')
        ok(failed(zcheck({'Example.SC2Map': good, 'CustomContent.sc2mod/DocumentInfo': b'x'})), 'GEN-PKG-01 unpacked mod folder fails')
        ok(failed(zcheck({'Example.SC2Map': good, 'Mods/readme.txt': b'x'})), 'GEN-PKG-01 Mods folder fails')
        ok(failed(zcheck({'Example.SC2Map': bad})), 'GEN-PKG-01 map depending on a local mod fails')
        ok(failed(zcheck({'Example.SC2Map': map_bytes(tmp, STOCK, STOCK + [CUSTOM])})), 'GEN-PKG-01 hidden dependency in DocumentHeader fails')
        ok(failed(zcheck({'Example.SC2Map': map_bytes(tmp, STOCK + [CUSTOM], STOCK)})), 'GEN-PKG-01 hidden dependency in DocumentInfo fails')
        online = 'bnet:CustomContent (Mod)/1.0/2,file:Mods/CustomContent.SC2Mod'
        ok(failed(zcheck({'Example.SC2Map': map_bytes(tmp, STOCK + [online])})), 'GEN-PKG-01 non-Blizzard online mod fails')
        spoof = 'bnet:Liberty (Mod)/0.0/999,file:Mods/CustomContent.SC2Mod'
        ok(not C.blizzard_dependency(spoof), 'GEN-PKG-01 a Blizzard name cannot hide a different local file')
        ok(failed(zcheck({'Example.SC2Map': good, 'nested.zip': zipped({'Mods/CustomContent.SC2Mod': b'mod'})})), 'GEN-PKG-01 nested ZIP with a mod fails')
        map_bytes(tmp)
        p = os.path.join(tmp, 'Example.SC2Map')
        files = reader.read_archive(p)
        ok(not failed(zcheck({'Folder/Example.SC2Map/' + k.replace('\\', '/'): v for k, v in files.items()})), 'GEN-PKG-01 unpacked self-contained map passes')
        badfiles = dict(files); del badfiles['DocumentHeader']
        ok(failed(C.check_files(badfiles)), 'GEN-PKG-01 missing header fails')
        ok(failed(zcheck({'README.md': b'no map'})), 'GEN-PKG-01 ZIP without a map fails')
        ok(failed(C.check_zip_bytes(b'not a zip', 'broken.zip')), 'GEN-PKG-01 unreadable ZIP fails')
        hdr = files['DocumentHeader']
        ok(C.header_dependencies(add_header_dependency(hdr, CUSTOM)) == STOCK + [CUSTOM], 'GEN-PKG-01 negative header mutation is valid')

        import checks as K
        import inspect
        import check_mod
        ok('selfcontained_delivery' in K.REGISTRY and K.REGISTRY['selfcontained_delivery']['rules'] == ['GEN-PKG-01'], 'GEN-PKG-01 is registered for map checks')
        ok('CSP.check_files' in inspect.getsource(check_mod.run_map), 'GEN-PKG-01 is called by check_mod.py')
        delivery_tests(ok, tmp)


def delivery_tests(ok, tmp):
    """Run the delivery tool itself on both fixtures, with the other checks stubbed."""
    spec = importlib.util.spec_from_file_location('deliver_selfcontained_test', os.path.join(ROOT, 'tools', 'deliver.py'))
    D = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(D)
    base = os.path.join(tmp, 'delivery')
    os.makedirs(os.path.join(base, 'tools'))
    for name in ('Design_Brief.md', 'Self_Review.md', 'Example_topdown.png', 'ledger.json'):
        for folder in (base, tmp):
            with open(os.path.join(folder, name), 'w') as fh:
                fh.write('fixture')
    outdir = os.path.join(base, 'output', 'delivery')
    zp = os.path.join(outdir, 'Example_delivery.zip')

    def run(info):
        map_bytes(tmp, info)
        code = 0
        rows = [dict(check='selfcontained_delivery', level='structural', status='PASS', msg='fixture', rules=['GEN-PKG-01'])]
        with mock.patch.object(D, 'HERE', os.path.join(base, 'tools')), \
             mock.patch.object(D.run_all, 'run', return_value=rows), \
             mock.patch.object(D.render, 'render_map', return_value=None), \
             mock.patch.object(D.PV, 'ledger_path', return_value=os.path.join(base, 'ledger.json')), \
             mock.patch.object(sys, 'argv', ['deliver.py', os.path.join(tmp, 'Example.SC2Map')]), \
             contextlib.redirect_stdout(io.StringIO()):
            try:
                D.main()
            except SystemExit as e:
                code = e.code
        return code

    code = run(STOCK)
    ok(code == 0 and os.path.isfile(zp) and not any(s == 'FAIL' for s, _ in C.check(zp)),
       'GEN-PKG-01 delivery tool writes a self-contained ZIP')
    previous = open(zp, 'rb').read() if os.path.isfile(zp) else None
    # The final ZIP check must block even if an earlier map check did not report the problem.
    code = run(STOCK + [CUSTOM])
    current = open(zp, 'rb').read() if os.path.isfile(zp) else None
    ok(code == 1 and current == previous and os.listdir(outdir) == ['Example_delivery.zip'],
       'GEN-PKG-01 delivery tool refuses a non-self-contained ZIP and keeps the previous delivery')


if __name__ == '__main__':
    results = []
    def ok(cond, msg):
        results.append(bool(cond)); print(('PASS ' if cond else 'FAIL ') + str(msg))
    run_tests(ok)
    print('selftest_selfcontained: %d FAIL of %d' % (results.count(False), len(results)))
    sys.exit(0 if all(results) else 1)
