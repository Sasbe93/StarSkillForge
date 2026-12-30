"""Selftest for attach methods, burrow and morph return buttons, and attached parts on body meshes."""
import os, sys, tempfile
import xml.etree.ElementTree as ET

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path[:0] = [os.path.join(ROOT, 'tools', p) for p in ('', 'checks', 'lib', 'sc2model')]
import checks_attachment_return as A
from sc2forge import custom, mpq, reader

XML = 'Base.SC2Data\\GameData\\AttachmentFixture.xml'


def encode(fs):
    return {k: v.encode() if isinstance(v, str) else v for k, v in fs.items()}


def catalog(xml):
    return {XML: ('<Catalog>' + xml + '</Catalog>').encode()}


def generated(parent='Roach', down='BurrowRoachDown', up='BurrowRoachUp', stock_form='RoachBurrowed'):
    c = custom.Catalog()
    c.custom_unit('VSF_Test', parent, 'Test', burrow=dict(form='VSF_TestBurrowed', down=down, up=up, stock_form=stock_form))
    return encode(c.files())


def edit(fs, old, new):
    out = {}
    found = 0
    for k, v in fs.items():
        if k.endswith('.xml'):
            s = v.decode()
            found += s.count(old)
            v = s.replace(old, new).encode()
        out[k] = v
    assert found, old
    return out


def select(fs, rule, notes=''):
    return A.check_files(fs, notes, only=rule)


def burst(method):
    return '<CActorAction id="VSF_Attack" parent="GenericAttack"><LaunchAttachQuery Methods="%s"/></CActorAction>' % method


def mesh_fixture(tmp):
    import m3common as C
    import selftest_unit_poses as P
    io = C.load_io_m3()
    p = os.path.join(tmp, 'body.m3')
    P.make(io, p, sequence='Stand 01', above=6, left_end=(0, 0, 0), right_end=(0, 0, 0))

    def model(z):
        sl = io.M3SectionList.load(p)
        m = sl.model if hasattr(sl, 'model') else sl[sl[0][0].model][0]
        bones = sl[m.bones]
        b = list(bones)[1]
        # Adjust the inverse bind pose so the skinned mesh stays in place while the attachment moves.
        rest = list(sl[m.bone_rests])[1]
        rest.matrix.w.z = -z
        b.location.default.z = z
        at = sl.section_for_reference(m, 'attachment_points', version=1)
        a = at.content_add()
        a.bone = 1
        sl.section_for_reference(a, 'name').content_from_string('Ref_Weapon Left 01')
        sl.resolve()
        q = os.path.join(tmp, 'changed.m3')
        sl.save(q)
        with open(q, 'rb') as f:
            return f.read()

    xml = '''<CModel id="VSF_Body"><Model value="Assets/Custom/Body.m3"/></CModel>
<CActorUnit id="VSF_Unit" unitName="VSF_Unit"><Model value="VSF_Body"/><On Terms="ActorCreation" Send="Create VSF_Part"/></CActorUnit>
<CActorModel id="VSF_Part" parent="ModelAddition"><Host Subject="_Selectable"/><HostSiteOps Ops="VSF_Site"/></CActorModel>
<CActorSiteOpAttach id="VSF_Site"><AttachQuery Methods="VSF_Point"/></CActorSiteOpAttach>
<CAttachMethodFilter id="VSF_Point"><Keys Keyword="Weapon" Index="1"/><Keys Keyword="Left"/></CAttachMethodFilter>'''

    def mesh(z, extra='', change=None):
        f = catalog((change(xml) if change else xml) + extra)
        f['Assets\\Custom\\Body.m3'] = model(z)
        return f

    return xml, mesh


def mutations(c, sub, rewrite):
    def invalid():
        p = os.path.join(c, 'Base.SC2Data', 'GameData', 'AttachmentFixture.xml')
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'wb') as f:
            f.write(catalog(burst('WeaponLeft'))[XML])

    def duplicate():
        p = os.path.join(c, 'Base.SC2Data', 'GameData', 'AttachmentFixture.xml')
        fs = old_burrow(generated())
        for k, v in fs.items():
            q = os.path.join(c, *k.replace('\\', '/').split('/'))
            os.makedirs(os.path.dirname(q), exist_ok=True)
            with open(q, 'wb') as f:
                f.write(v)
    def detached():
        with tempfile.TemporaryDirectory(prefix='attachment_mutation_') as tmp:
            _, mesh = mesh_fixture(tmp)
            fs = mesh(1.9)
        for k, v in fs.items():
            q = os.path.join(c, *k.replace('\\', '/').split('/'))
            os.makedirs(os.path.dirname(q), exist_ok=True)
            with open(q, 'wb') as f:
                f.write(v)

    def unreadable():
        fs = catalog('''<CModel id="VSF_Body"><Model value="Assets/Custom/Body.m3"/></CModel><CActorUnit id="VSF_Unit" unitName="VSF_Unit"><Model value="VSF_Body"/><On Terms="ActorCreation" Send="Create VSF_Part"/></CActorUnit><CActorModel id="VSF_Part" parent="ModelAddition"><Host Subject="_Selectable"/><HostSiteOps Ops="VSF_Site"/></CActorModel><CActorSiteOpAttach id="VSF_Site"><AttachQuery Methods="Weapon"/></CActorSiteOpAttach>''')
        fs['Assets\\Custom\\Body.m3'] = b'not a model'
        for k, v in fs.items():
            q = os.path.join(c, *k.replace('\\', '/').split('/'))
            os.makedirs(os.path.dirname(q), exist_ok=True)
            with open(q, 'wb') as f:
                f.write(v)

    out = {
        'attack uses an undefined attach method': ('attach_methods', invalid),
        'burrowed form appends a second unburrow button': ('morph_return_buttons', duplicate),
        'attached part host model cannot be read': ('attached_parts_on_mesh', unreadable),
    }
    import m3common as C
    if C.find_m3studio():
        out['attached part floats away from body mesh'] = ('attached_parts_on_mesh', detached)
    return out


def old_burrow(fs):
    return edit(fs, '<LayoutButtons index="1" AbilCmd="VSF_TestBurrowUp,Execute"',
                '<LayoutButtons Face="BurrowUp" Type="AbilCmd" AbilCmd="VSF_TestBurrowUp,Execute" Row="2" Column="4"')


def run_tests(ok):
    def expect(name, fs, rule, count, text='', notes=''):
        rows = select(fs, rule, notes)
        fails = [m for s, m in rows if s == 'FAIL']
        good = len(fails) == count and (not text or any(text in m for m in fails))
        if count == 0:
            good = good and bool(rows) and all(s == 'PASS' for s, _ in rows)
        ok(good, '%s %s%s' % (rule, name, '' if good else ' -> %r' % (rows,)))

    R = A.R_ATTACH
    expect('unknown left attack method fails', catalog(burst('WeaponLeft')), R, 1, 'WeaponLeft')
    expect('unknown right attack method fails', catalog(burst('WeaponRight')), R, 1, 'WeaponRight')
    expect('stock side filters pass', catalog(burst('AMFilterWeaponLeft') + burst('AMFilterWeaponRight').replace('VSF_Attack', 'VSF_Attack2')), R, 0)
    expect('direct indexed attachment point passes', catalog(burst('Weapon 1')), R, 0)
    expect('template token passes', catalog(burst('$GenericAttackLaunchMethods')), R, 0)
    expect('undefined method inside a chain fails', catalog(burst('AMFilterTarget MissingMethod')), R, 1, 'MissingMethod')
    expect('project-defined attach method passes', catalog('<CAttachMethodFilter id="VSF_Left"><Keys Keyword="Weapon"/><Keys Keyword="Left"/></CAttachMethodFilter>' + burst('VSF_Left')), R, 0)
    expect('unknown method on an attach site fails', catalog('<CActorSiteOpAttach id="VSF_Site"><AttachQuery Methods="MissingSite"/></CActorSiteOpAttach>'), R, 1, 'MissingSite')

    R = A.R_RETURN
    pairs = [
        ('Drone', 'BurrowDroneDown', 'BurrowDroneUp', 'DroneBurrowed', 8, 1),
        ('Zergling', 'BurrowZerglingDown', 'BurrowZerglingUp', 'ZerglingBurrowed', 6, 1),
        ('Roach', 'BurrowRoachDown', 'BurrowRoachUp', 'RoachBurrowed', 6, 1),
        ('Infestor', 'BurrowInfestorDown', 'BurrowInfestorUp', 'InfestorBurrowed', 7, 4),
        ('Queen', 'BurrowQueenDown', 'BurrowQueenUp', 'QueenBurrowed', 8, 1),
        ('SwarmHostMP', 'MorphToSwarmHostBurrowedMP', 'MorphToSwarmHostMP', 'SwarmHostBurrowedMP', 6, 0),
    ]
    for parent, down, up, form, di, ui in pairs:
        fs = generated(parent, down, up, form)
        units = {}
        for k, v in fs.items():
            if k.endswith('.xml'):
                for e in ET.fromstring(v):
                    if e.tag == 'CUnit':
                        units[e.get('id')] = e
        def buttons(u, abil):
            return [b.attrib for b in units[u].iter('LayoutButtons') if b.get('AbilCmd') == abil]
        dn = buttons('VSF_Test', 'VSF_TestBurrowDown,Execute')
        upp = buttons('VSF_TestBurrowed', 'VSF_TestBurrowUp,Execute')
        ok(dn == [{'index': str(di), 'AbilCmd': 'VSF_TestBurrowDown,Execute'}] and
           upp == [{'index': str(ui), 'AbilCmd': 'VSF_TestBurrowUp,Execute'}],
           'GEN-MORPH-06 helper rebinds inherited burrow and unburrow buttons of %s' % parent)
        expect('helper output for %s passes' % parent, fs, R, 0)

    c = custom.Catalog()
    refused = False
    try:
        c.custom_unit('VSF_Test', 'Roach', 'Test', burrow=dict(form='VSF_TestBurrowed', down='BurrowRoachDown',
                      up='BurrowRoachUp', stock_form='RoachBurrowed', button_index=None, form_button_index=None))
        c = custom.Catalog()
        c.custom_unit('VSF_Marine', 'Marine', 'Marine', burrow=dict(form='VSF_MarineBurrowed', down='BurrowRoachDown',
                      up='BurrowRoachUp', stock_form='RoachBurrowed'))
    except AssertionError as e:
        refused = 'no inherited' in str(e)
    ok(refused, 'GEN-MORPH-06 helper refuses to append a burrow button when no inherited button exists')

    fs = generated()
    expect('appended duplicate unburrow fails', old_burrow(fs), R, 3, 'appended')
    removed = edit(fs, '<LayoutButtons index="1" AbilCmd="VSF_TestBurrowUp,Execute"',
                   '<LayoutButtons index="1" removed="1"')
    expect('removed unburrow button fails', removed, R, 1, '0 button(s)')
    missing = edit(fs, '<AbilArray Link="VSF_TestBurrowUp" />', '') if any(b'<AbilArray Link="VSF_TestBurrowUp" />' in v for v in fs.values()) else edit(fs, '<AbilArray Link="VSF_TestBurrowUp"/>', '')
    expect('return button whose ability is missing fails', missing, R, 1, 'which is not on the unit')
    appended = edit(fs, '</CardLayouts>', '<LayoutButtons Face="Stop" Type="Passive" Row="2" Column="4"/></CardLayouts>')
    rows = select(appended, R)
    ok(len([1 for s, m in rows if s == 'FAIL' and 'VSF_TestBurrowed' in m]) == 1,
       'GEN-MORPH-06 passive button appended on the return button cell fails')

    custom_pair = '''<CUnit id="VSF_A"><AbilArray Link="VSF_ToB"/><CardLayouts><LayoutButtons Face="SiegeMode" Type="AbilCmd" AbilCmd="VSF_ToB,Execute" Row="2" Column="0"/></CardLayouts></CUnit>
<CUnit id="VSF_B"><AbilArray Link="VSF_ToA"/><CardLayouts><LayoutButtons Face="Unsiege" Type="AbilCmd" AbilCmd="VSF_ToA,Execute" Row="2" Column="0"/></CardLayouts></CUnit>
<CAbilMorph id="VSF_ToB"><InfoArray index="0" Unit="VSF_B"/></CAbilMorph>
<CAbilMorph id="VSF_ToA"><InfoArray index="0" Unit="VSF_A"/></CAbilMorph>'''
    expect('independent reversible morph cards pass', catalog(custom_pair), R, 0)
    expect('two copies of a return command fail', catalog(custom_pair.replace('</CardLayouts></CUnit>\n<CAbilMorph', '<LayoutButtons Face="Unsiege" Type="AbilCmd" AbilCmd="VSF_ToA,Execute" Row="1" Column="0"/></CardLayouts></CUnit>\n<CAbilMorph', 1)), R, 1, '2 button(s)')
    expect('invalid return command fails', catalog(custom_pair.replace('VSF_ToA,Execute', 'VSF_ToA,Cancel')), R, 1, 'need exactly one working button')
    one_way = '<CUnit id="VSF_A"><AbilArray Link="VSF_ToB"/></CUnit><CUnit id="VSF_B"/><CAbilMorph id="VSF_ToB"><InfoArray index="0" Unit="VSF_B"/></CAbilMorph>'
    expect('one-way morph needs no return button', catalog(one_way), R, 0)

    import m3common as C
    if C.find_m3studio():
        import selftest_unit_poses as P
        io = C.load_io_m3()
        with tempfile.TemporaryDirectory(prefix='attachment_selftest_') as tmp:
            p = os.path.join(tmp, 'body.m3')
            P.make(io, p, sequence='Stand 01', above=6, left_end=(0, 0, 0), right_end=(0, 0, 0))

            xml, mesh = mesh_fixture(tmp)

            M = A.R_MESH
            expect('attached part on the body passes', mesh(1.2), M, 0)
            expect('attached part at the distance limit passes', mesh(1.35), M, 0)
            expect('detached attached part fails', mesh(1.9), M, 1, 'Ref_Weapon Left 01')
            expect('documented floating part passes', mesh(1.9), M, 0, notes='ATTACHED_PART_OFFSET: VSF_Part :: floating crystal above the body')
            expect('exemption for another part does not pass', mesh(1.9), M, 1, 'VSF_Part', notes='ATTACHED_PART_OFFSET: VSF_Other :: floating crystal above the body')
            expect('wildcard exemption does not pass', mesh(1.9), M, 1, 'VSF_Part', notes='ATTACHED_PART_OFFSET: * :: floating crystal above the body')
            wrong = lambda x: x.replace('Keyword="Left"', 'Keyword="Right"')
            expect('filter matching no model point fails', mesh(1.2, change=wrong), A.R_ATTACH, 1, 'matches no attachment point')
            expect('matching indexed model point passes', mesh(1.2), A.R_ATTACH, 0)
            broken = mesh(1.2)
            broken['Assets\\Custom\\Body.m3'] = b'not a model'
            expect('unreadable attached body fails', broken, M, 1, 'cannot read model')
    else:
        print('SKIP attachment mesh selftests: m3studio io_m3.py not found')

    # End to end through a map generated by the repository's builder.
    import checks, runpy
    with tempfile.TemporaryDirectory(prefix='attachment_map_') as tmp:
        runpy.run_path(os.path.join(ROOT, 'tests', 'fixtures', 'good_mission.py'))['make']().build(
            os.path.join(tmp, 'Fixture.SC2Map'))
        base = reader.read_folder(os.path.join(tmp, 'Fixture_components'))
        for name, fs, expected in (
            ('good', merged(generated(), catalog(burst('AMFilterWeaponLeft'))), ['PASS', 'PASS']),
            ('bad', merged(old_burrow(generated()), catalog(burst('WeaponLeft'))), ['FAIL', 'FAIL']),
        ):
            archive = os.path.join(tmp, name + '.SC2Map')
            mpq.write(archive, merged(base, fs))
            ctx = checks.Ctx(archive)
            actual = [checks.REGISTRY[n]['fn'](ctx) for n in ('attach_methods', 'morph_return_buttons')]
            statuses = ['FAIL' if any(s == 'FAIL' for s, _ in r) else 'PASS' for r in actual]
            ok(statuses == expected, 'attachment and return checks on %s map archive: %r' % (name, actual))


def merged(a, b):
    out = dict(a)
    out.update(b)
    return out


if __name__ == '__main__':
    results = []
    def ok(c, m):
        results.append(bool(c))
        print(('PASS ' if c else 'FAIL ') + m)
    run_tests(ok)
    sys.exit(0 if all(results) else 1)
