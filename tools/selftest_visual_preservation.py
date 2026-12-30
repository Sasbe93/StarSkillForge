"""Positive and negative fixtures for version regression, morph actor cleanup and merged model checks."""
import json, os, struct, sys, tempfile, types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'checks'))
sys.path.insert(0, os.path.join(HERE, 'lib'))
import checks_visual_preservation as V

FAILS = []


def ok(cond, msg):
    print(('PASS ' if cond else 'FAIL ') + msg)
    if not cond:
        FAILS.append(msg)


def xml(body):
    return ('<Catalog>' + body + '</Catalog>').encode()


ACT = 'Base.SC2Data\\GameData\\ActorData.xml'


def fails(rows):
    if rows and isinstance(rows[0], dict):
        return [r for r in rows if r['status'] == 'FAIL']
    return [r for r in rows if r[0] == 'FAIL']


def make_m3(bones, seqs):
    """Minimal MD34 file with bones, sequences and animation collections."""
    sections = []

    def add(tag, blob, n, version=0):
        sections.append((tag, blob, n, version))

    def ref(n, i):
        return struct.pack('<III', n, i, 0)

    def char(s):
        b = s.encode() + b'\x00'
        add(b'CHAR', b, len(b))
        return ref(len(b), len(sections) - 1)

    bone_refs = [char(b) for b in bones]
    add(b'BONE', b''.join(b'\xff' * 4 + r + b'\x00' * 144 for r in bone_refs), len(bones), 1)
    seq_entries, stc, stg = [], [], []
    for si, (name, count) in enumerate(seqs.items()):
        nr = char(name)
        seq_entries.append(b'\xff' * 8 + nr + b'\x00' * 72)
        add(b'U32_', b''.join(struct.pack('<I', 100 + j) for j in range(count)) + struct.pack('<I', 0x65bd3215), count + 1)
        ids = ref(count + 1, len(sections) - 1)
        stc.append(nr + b'\x00' * 8 + ids + b'\x00' * (204 - 32))
        add(b'U32_', struct.pack('<I', si), 1)
        stg.append(nr + ref(1, len(sections) - 1))
    add(b'SEQS', b''.join(seq_entries), len(seq_entries), 2)
    add(b'STC_', b''.join(stc), len(stc), 4)
    add(b'STG_', b''.join(stg), len(stg), 0)
    body = bytearray(b'43DM' + b'\x00' * 20)
    index = bytearray()
    for tag, blob, n, version in sections:
        index += tag[::-1] + struct.pack('<III', len(body), n, version)
        body += blob
    struct.pack_into('<II', body, 4, len(body), len(sections))
    return bytes(body + index)


def on(terms, send, target=None):
    return '<On Terms="%s" Send="%s"%s/>' % (terms, send, (' Target="%s"' % target) if target else '')


def morph_files(finish='Destroy', cancel=True, conditional=False, attachments=True, clean_attachments=True,
                target_opacity=True, fade=True):
    start = 'AbilMorph.*.Start; MorphFrom Base'
    fin = 'AbilMorph.*.Finish; MorphFrom Base'
    ev = []
    if fade:
        ev += [on(start, 'SetOpacity 0 0.25'), on(start, 'Create Cocoon')]
    if attachments:
        ev += [on('ActorCreation', 'Create Part')]
    if finish:
        terms = fin + ('; ValidateUnit SomeCondition' if conditional else '')
        ev.append(on(terms, finish))
    if cancel:
        ev.append(on('AbilMorph.*.Cancel; MorphFrom Base', 'SetOpacity 1 0.25'))
    tf = fin + '; MorphTo Upgraded'
    te = [on(tf, 'Create')]
    if clean_attachments:
        te += [on(tf, 'Destroy', x) for x in ('Part', 'Cocoon', 'Glow')]
    if target_opacity:
        te.append(on(tf, 'SetOpacity 1'))
    actors = ''.join([
        '<CActorUnit id="Base" unitName="Base">' + ''.join(ev) + '</CActorUnit>',
        '<CActorUnit id="Upgraded" unitName="Upgraded">' + ''.join(te) + '</CActorUnit>',
        '<CActorUnit id="Unrelated" unitName="Unrelated">' + on('AbilMorph.*.Finish; MorphTo Unrelated', 'Create') + '</CActorUnit>',
        '<CActorModel id="Part" parent="ModelAddition"/>',
        '<CActorModel id="Cocoon" parent="ModelAddition"/>',
        '<CActorModel id="Glow" parent="ModelAddition"><Host Subject="_Selectable"/>' + on('Behavior.Active.On', 'Create') + '</CActorModel>',
    ])
    actors = actors.replace(on('Behavior.Active.On', 'Create'), '')
    actors += '<CActorModel id="Relay">' + on('Behavior.Active.On', 'Create Glow') + '</CActorModel>'
    return {
        ACT: xml(actors),
        'Base.SC2Data/GameData/UnitData.xml': xml('<CUnit id="Base"><AbilArray Link="Upgrade"/><BehaviorArray Link="Pulse"/></CUnit>'),
        'Base.SC2Data/GameData/AbilData.xml': xml('<CAbilMorph id="Upgrade"><InfoArray Unit="Upgraded"/></CAbilMorph>'),
        'Base.SC2Data/GameData/BehaviorData.xml': xml('<CBehaviorBuff id="Pulse"><PeriodicEffect value="Apply"/></CBehaviorBuff><CBehaviorBuff id="Active"/>'),
        'Base.SC2Data/GameData/EffectData.xml': xml('<CEffectApplyBehavior id="Apply"><Behavior value="Active"/></CEffectApplyBehavior>'),
    }


def main():
    actors = xml('<CActorUnit id="Tower"><Model value="TowerModel"/>' +
                 on('AbilMorph.*.Start', 'SetOpacity 0') + on('ActorCreation', 'Create TowerPart') + '</CActorUnit>')
    base = {
        ACT: actors,
        'Base.SC2Data/GameData/UnitData.xml': xml('<CUnit id="Tower"><UnitIcon value="old.dds"/><CardLayouts index="0"/></CUnit>'),
        'Base.SC2Data/GameData/ModelData.xml': xml('<CModel id="TowerModel"><Model value="Assets\\Tower.m3"/></CModel>'),
        'Base.SC2Data/GameData/WeaponData.xml': xml('<CWeaponLegacy id="TowerWeapon"><Range value="6"/></CWeaponLegacy>'),
        'Base.SC2Data/GameData/SoundData.xml': xml('<CSound id="TowerSound"><AssetArray File="a.ogg"/></CSound>'),
        'Assets\\Tower.m3': b'old model',
        'MapScript.galaxy': b'void f() {}',
    }
    ok(V.compare_versions(base, dict(base)) == [], 'identical versions have no differences')
    changes = dict(base)
    changes[ACT] = actors.replace(b'TowerModel', b'OtherModel').replace(b'SetOpacity 0', b'SetOpacity 0.5')
    changes['Base.SC2Data/GameData/UnitData.xml'] = base['Base.SC2Data/GameData/UnitData.xml'].replace(b'old.dds', b'new.dds')
    changes['Base.SC2Data/GameData/WeaponData.xml'] = base['Base.SC2Data/GameData/WeaponData.xml'].replace(b'"6"', b'"7"')
    changes['Base.SC2Data/GameData/SoundData.xml'] = base['Base.SC2Data/GameData/SoundData.xml'].replace(b'a.ogg', b'b.ogg')
    changes['Assets\\Tower.m3'] = b'new model'
    changes['MapScript.galaxy'] = b'void g() {}'
    rows = V.compare_versions(base, changes)
    keys = {r['key'] for r in rows}
    expected = {'ActorData/CActorUnit/Tower/Model', 'ActorData/CActorUnit/Tower/On[morph]',
                'UnitData/CUnit/Tower/UnitIcon', 'WeaponData/CWeaponLegacy/TowerWeapon/Range',
                'SoundData/CSound/TowerSound/AssetArray', 'asset/Assets/Tower.m3', 'script/MapScript.galaxy'}
    ok(expected <= keys and len(fails(rows)) == len(rows), 'unlisted model, icon, morph, weapon, sound, asset and script changes fail')
    decided = [{'match': '^ActorData/CActorUnit/Tower/Model$', 'decision': 'User approved the replacement tower model'}]
    rows2 = V.compare_versions(base, changes, decided)
    ok(len(fails(rows2)) == len(rows) - 1, 'a decided change approves only the listed field')
    for bad in ([{'match': '.*', 'decision': ''}], {'match': 'x'}, [{'decision': 'missing match'}]):
        try:
            V.compare_versions(base, changes, bad)
            ok(False, 'invalid decision list is rejected')
        except ValueError:
            ok(True, 'invalid decision list is rejected')

    ok(not V.morph_cleanup(morph_files()), 'destroyed faded actor with cleaned attachments passes')
    ok(any('finish' in m for s, m in fails(V.morph_cleanup(morph_files(finish='')))), 'missing cleanup on morph finish fails')
    ok(any('cancel' in m for s, m in fails(V.morph_cleanup(morph_files(cancel=False)))), 'missing restoration on morph cancel fails')
    ok(bool(fails(V.morph_cleanup(morph_files(conditional=True)))), 'conditional cleanup does not guarantee restoration')
    r = V.morph_cleanup(morph_files(clean_attachments=False))
    ok(all(any(x in m for s, m in fails(r)) for x in ('Part', 'Cocoon', 'Glow')), 'leftover parts, cocoon and behaviour attachment fail')
    ok(not any('Unrelated' in m for s, m in r), 'unrelated morph target is ignored')
    r = V.morph_cleanup(morph_files(target_opacity=False))
    ok(any(s == 'WARN' and 'opacity 1' in m for s, m in r), 'target without explicit opacity restoration warns')
    shared = {ACT: xml('<CActorUnit id="Siege">' + on('AbilMorph.*.Start', 'SetOpacity 0') +
                       on('AbilMorph.*.Finish', 'SetOpacity 1') + on('AbilMorph.*.Cancel', 'SetOpacity 1') + '</CActorUnit>')}
    ok(not V.morph_cleanup(shared), 'shared actor restored on finish and cancel passes')
    ok(not V.morph_cleanup(morph_files(fade=False, clean_attachments=False)), 'morph without a fading actor is not affected')

    bones = ['Bone%02d' % i for i in range(20)]
    src = make_m3(bones, {'Stand': 12, 'Attack': 15})
    info = V.m3_info(src)
    ok(info['bones'] == bones and info['tracks'] == {'Stand': 12, 'Attack': 15}, 'M3 reader counts bones and animation tracks')
    good = make_m3(bones + ['Head'], {'Stand': 13, 'Attack': 15})
    ok(not V.merged_check(V.m3_info(good), info), 'merged model retaining source skeleton and animations passes')
    small = make_m3(bones[:3], {'Stand': 1, 'Attack': 1})
    ok(len(fails(V.merged_check(V.m3_info(small), info))) >= 3, 'merged model with reduced skeleton and tracks fails')
    lost_idle = make_m3(bones, {'Stand': 1, 'Attack': 40})
    ok(any('sequence Stand' in m for s, m in fails(V.merged_check(V.m3_info(lost_idle), info))),
       'lost idle tracks fail even when another sequence has more tracks')
    renamed = make_m3(['New%02d' % i for i in range(20)], {'Stand': 12, 'Attack': 15})
    ok(bool(fails(V.merged_check(V.m3_info(renamed), info))), 'replaced skeleton with the same bone count fails')
    try:
        V.m3_info(b'not a model')
        ok(False, 'invalid model is rejected')
    except ValueError:
        ok(True, 'invalid model is rejected')

    import checks
    checks_mod = sys.modules['checks']
    ok('morph_actor_cleanup' in checks_mod.REGISTRY and 'merged_model_skeleton' in checks_mod.REGISTRY,
       'morph and merged model checks are registered')
    manifest = json.dumps([{'merged': 'Assets\\Merged.m3', 'source': info}]).encode()
    for data, bad in ((good, False), (small, True)):
        c = types.SimpleNamespace(files={'StarSkillForge\\merged_models.json': manifest, 'Assets\\Merged.m3': data})
        r = checks_mod.REGISTRY['merged_model_skeleton']['fn'](c)
        ok(bool(fails(r)) == bad, 'embedded merged model check ' + ('fails reduced model' if bad else 'passes retained model'))
    c = types.SimpleNamespace(files=morph_files(finish=''))
    ok(bool(fails(checks_mod.REGISTRY['morph_actor_cleanup']['fn'](c))), 'registered morph check reports missing cleanup')

    with tempfile.TemporaryDirectory() as td:
        root = os.path.join(td, 'map')
        for n, v in base.items():
            p = os.path.join(root, n.replace('\\', '/'))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, 'wb') as f:
                f.write(v)
        rep = os.path.join(td, 'report.md')
        ok(V.main(['version', root, root, '--report', rep]) == 0 and os.path.isfile(rep), 'command line writes a passing report')
    print('selftest_visual_preservation: %d FAIL' % len(FAILS))
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
