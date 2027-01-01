"""Selftest for running unit-model checks from the main map and mod checks."""
import json, os, runpy, subprocess, sys, tempfile
from unittest import mock

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path[:0] = [os.path.join(ROOT, 'tools', p) for p in ('', 'checks', 'lib', 'sc2model')]
import m3common as C
import checks_unit_models as U
import selftest_portrait as T
import selftest_unit_poses as P

results = []


def expect(name, condition, detail=''):
    results.append(bool(condition))
    print(('PASS ' if condition else 'FAIL ') + name + ('' if condition else ': ' + str(detail)))


def read(path):
    with open(path, 'rb') as f:
        return f.read()


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(data)


def catalog():
    return b'''<Catalog>
<CModel id="VSF_UnitModel"><Model value="Assets/Custom/Unit.m3"/></CModel>
<CModel id="VSF_Portrait"><Model value="Assets/Units/Test/Face.m3"/></CModel>
<CActorUnit id="VSF_Unit"><Model value="VSF_UnitModel"/><PortraitModel value="VSF_Portrait"/></CActorUnit>
</Catalog>'''


def issues(rows):
    return [r for r in rows if r[0] in ('FAIL', 'WARN')]


def mutations(c, sub, rewrite):
    def corrupt():
        path = os.path.join(c, 'Assets', 'Units', 'VSF_UnitModelFixture.m3')
        write(path, b'not an M3 model')

    def nonlooping():
        path = os.path.join(c, 'Assets', 'Units', 'VSF_UnitModelFixture.m3')
        os.makedirs(os.path.dirname(path), exist_ok=True)
        T._write_real_portrait(C.load_io_m3(), path, [('Stand', 1)], [('Body', 0, 1)])

    out = {'imported unit model cannot be read': ('imported_unit_models', corrupt)}
    if C.find_m3studio():
        out['imported unit model does not loop'] = ('imported_unit_models', nonlooping)
    return out


def main():
    io = C.load_io_m3()
    from sc2forge import reader, mpq
    import check_mod as CM
    with tempfile.TemporaryDirectory(prefix='unit_models_main_') as tmp:
        good, bad, asym, pose = [os.path.join(tmp, n + '.m3') for n in ('good', 'bad', 'asym', 'pose')]
        T._write_real_portrait(io, good, [('Stand', 0), ('Stand 01', 0)], [('Body', 0, 1)])
        T._write_real_portrait(io, bad, [('Stand', 0), ('Stand 01', 1)], [('Body', 0, 1)])
        P.make(io, asym, sequence='Burrow', right_end=(0, 0, 0))
        P.make(io, pose)
        unit = 'Assets/Custom/Unit.m3'
        xml = 'Base.SC2Data/GameData/ActorData.xml'
        portrait = 'Assets/Units/Test/Face.m3'
        effect = 'Assets/Effects/Flash.m3'

        def files(data):
            dds = b'DDS ' + bytes(124) + bytes(512)
            return {xml: catalog(), unit: data, portrait: read(bad), effect: b'effect',
                    'Assets/Textures/Body_Diffuse.dds': dds, 'Assets/Textures/Body_Normal.dds': dds,
                    'Assets/Textures/Body_Specular.dds': dds}

        rows = U.check_files(files(read(good)))
        expect('looping unit model passes and portrait and effect are separate',
               len(rows) == 1 and rows[0][0] == 'PASS' and unit in rows[0][1], rows)
        rows = U.check_files(files(read(bad)))
        expect('non-looping unit model fails',
               len(issues(rows)) == 1 and issues(rows)[0][0] == 'FAIL' and 'GEN-PORTRAIT-01' in issues(rows)[0][1]
               and 'Stand 01' in issues(rows)[0][1], rows)
        rows = U.check_files(dict(files(read(bad)), **{'Assets/Buildings/Test/Building.m3': read(bad)}))
        expect('unreferenced building asset is checked', any('Building.m3' in m for _, m in issues(rows)), rows)
        rows = U.check_files(files(b'not a model'))
        expect('unreadable unit model fails', len(issues(rows)) == 1 and issues(rows)[0][0] == 'FAIL'
               and 'cannot read model' in issues(rows)[0][1], rows)
        rows = U.check_files({})
        expect('no imported models passes', rows == [('PASS', 'GEN-PORTRAIT-01 no imported unit or building models to check')], rows)
        rows = U.check_files(files(read(pose)))
        expect('symmetric pose model passes', not issues(rows), rows)
        rows = U.check_files(files(read(asym)))
        expect('asymmetry warning reaches the main checks', len(issues(rows)) == 1 and issues(rows)[0][0] == 'WARN'
               and 'GEN-MODEL-SYMMETRY-01' in issues(rows)[0][1], rows)
        note = 'MODE_ASYMMETRY: %s | Wing_L/Wing_R :: mutation changed the right wing (GEN-MODEL-SYMMETRY-01)' % unit
        rows = U.check_files(files(read(asym)), note)
        expect('documented exception of this model is applied', not issues(rows)
               and any('documented asymmetry Wing_L/Wing_R' in m for _, m in rows), rows)
        rows = U.check_files(files(read(asym)), note.replace(unit, 'Assets/Custom/Other.m3'))
        expect('exception of another model is not applied', len(issues(rows)) == 1 and issues(rows)[0][0] == 'WARN', rows)
        rows = U.check_files(files(read(asym)), 'MODE_ASYMMETRY: %s | Wing_L/Wing_R :: ok' % unit)
        expect('invalid exception fails', len(issues(rows)) == 1 and issues(rows)[0][0] == 'FAIL', rows)
        with mock.patch.object(C, 'find_m3studio', return_value=None):
            rows = U.check_files(files(read(good)))
        expect('missing m3studio reports the unchecked model', len(rows) == 1 and rows[0][0] == 'WARN'
               and unit in rows[0][1] and 'not checked' in rows[0][1], rows)
        with mock.patch.object(U, 'CHECKER', os.path.join(tmp, 'missing.py')):
            rows = U.check_files(files(read(good)))
        expect('crashed checker fails', len(rows) == 1 and rows[0][0] == 'FAIL' and 'could not run' in rows[0][1], rows)

        # material audit: ARGB emissive + ADD blend floods the mesh (solid colour)
        matbad = os.path.join(tmp, 'matbad.m3')
        sl = io.M3SectionList.load(good); mm = sl[sl[0][0].model][0]
        if mm.materials_standard.entries:
            mat = sl[mm.materials_standard][0]
            if mat.layer_emis1.entries:
                sl[mat.layer_emis1][0].color_channels = 1
                mat.blend_mode_emis1 = 2
                sl.save(matbad)
                rows = U.material_findings(files(read(matbad)), [(unit, read(matbad))])
                expect('ARGB emissive ADD material fails the audit',
                       any(r[0] == 'FAIL' and 'floods' in r[1] for r in rows), rows)
                rows = U.material_findings(files(read(good)), [(unit, read(good))])
                expect('stock-pattern material passes the audit', not rows, rows)
        # measured quality audit: diffuse-only body material renders flat vs stock
        flat = os.path.join(tmp, 'flat.m3')
        sl = io.M3SectionList.load(good); mm = sl[sl[0][0].model][0]
        if mm.materials_standard.entries:
            mat = sl[mm.materials_standard][0]
            mat.layer_norm.entries = 0
            mat.layer_spec.entries = 0
            sl.save(flat)
            rows = U.material_findings(files(read(flat)), [(unit, read(flat))])
            expect('diffuse-only body material fails the quality audit',
                   any(r[0] == 'FAIL' and 'no normal and specular layer' in r[1] for r in rows), rows)
            rows = U.material_findings(files(read(flat)), [(unit, read(flat))],
                                       'MATERIAL_QUALITY_OK: %s :: unlit hologram prop, flat by design' % unit)
            expect('declared material-quality exception passes', not rows, rows)
            rows = U.material_findings(files(read(flat)), [(unit, read(flat))],
                                       'MATERIAL_QUALITY_OK: Assets/Custom/Other.m3 :: unlit hologram prop, flat by design')
            expect('exception of another model does not pass the quality audit',
                   any(r[0] == 'FAIL' and 'no normal and specular layer' in r[1] for r in rows), rows)
        build = os.path.join(tmp, 'build')
        os.makedirs(build)
        runpy.run_path(os.path.join(ROOT, 'tests', 'fixtures', 'good_mission.py'))['make']().build(
            os.path.join(build, 'Fixture.SC2Map'))
        comp = os.path.join(build, 'Fixture_components')
        write(os.path.join(comp, *xml.split('/')), catalog())
        mod = os.path.join(tmp, 'mod', 'Fixture.SC2Mod')
        write(os.path.join(mod, *xml.split('/')), catalog())
        dds = b'DDS ' + bytes(124) + bytes(512)
        for tex in ('Body_Diffuse', 'Body_Normal', 'Body_Specular'):
            write(os.path.join(comp, 'Assets', 'Textures', tex + '.dds'), dds)
            write(os.path.join(mod, 'Assets', 'Textures', tex + '.dds'), dds)
        for label, src, count in (('good', good, 0), ('bad', bad, 1)):
            write(os.path.join(comp, *unit.split('/')), read(src))
            archive = os.path.join(build, label + '.SC2Map')
            mpq.write(archive, reader.read_folder(comp))
            out = os.path.join(tmp, label + '.json')
            subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'checks', 'run_all.py'), archive,
                            '--map-only', '--json', out], capture_output=True, text=True)
            with open(out, encoding='utf-8') as f:
                report = [r for r in json.load(f) if r['check'] == 'imported_unit_models']
            fails = [r for r in report if r['status'] == 'FAIL']
            expect('run_all.py reports %d failure(s) for the %s generated map' % (count, label),
                   bool(report) and len(fails) == count and all(U.norm(unit) in U.norm(r['msg']) for r in report), report)
            write(os.path.join(mod, *unit.split('/')), read(src))
            report = [r for r in CM.run(mod) if U.norm(unit) in U.norm(r[1])]
            fails = [r for r in report if r[0] == 'FAIL' and 'GEN-PORTRAIT-01' in r[1]]
            expect('check_mod.py reports %d failure(s) for the %s generated mod' % (count, label),
                   bool(report) and len(fails) == count, report)

    print('%d/%d passed' % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main())
