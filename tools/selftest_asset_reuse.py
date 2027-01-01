#!/usr/bin/env python3
"""Selftest: fresh-or-justified loading art / model reuse, Protoss shield attach,
target attach volumes (MIS-SD-05, MIS-CUSTOM-07/08/09). Known-bad/known-good."""
import hashlib, json, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'checks')); sys.path.insert(0, os.path.join(HERE, 'lib'))
import checks_asset_reuse as R

JUST = 'the same shrine returns as the chapter objective, so its established look is the story point here'
IMG_A = b'DDS ' + bytes(200) + b'alpha-image'
IMG_B = b'DDS ' + bytes(200) + b'beta-image-different'
def make_m3(bones, points, volumes):
    # Minimal MD34: header, section index, BONE/ATT_/ATVL/CHAR sections.
    import struct as _st
    secs = []  # (tag, version, payload)
    char_secs = []
    def char_ref(name):
        raw = name.encode() + b'\x00'
        char_secs.append(raw)
        return raw
    bone_payload = b''
    refs = []
    for bname in bones:
        refs.append(char_ref(bname))
    point_refs = [char_ref(pname) for pname, _ in points]
    # section order: BONE, ATT_, ATVL, then CHAR sections; refs index into it
    base = 3
    for i, raw in enumerate(refs):
        e = bytearray(160); _st.pack_into('<II', e, 4, len(raw), base + i); bone_payload += bytes(e)
    att_payload = b''
    for j, ((pname, bone), raw) in enumerate(zip(points, point_refs)):
        e = bytearray(20); _st.pack_into('<i', e, 0, -1)
        _st.pack_into('<II', e, 4, len(raw), base + len(refs) + j)
        _st.pack_into('<I', e, 16, bone); att_payload += bytes(e)
    vol_payload = b''
    for bone, shape, size0 in volumes:
        e = bytearray(116); _st.pack_into('<IIII', e, 0, bone, bone, shape, bone)
        _st.pack_into('<fff', e, 104, size0, 0.0, 0.0); vol_payload += bytes(e)
    secs = [(b'BONE', 1, bone_payload, len(bones)), (b'ATT_', 1, att_payload, len(points)),
            (b'ATVL', 0, vol_payload, len(volumes))]
    secs += [(b'CHAR', 0, raw, len(raw)) for raw in char_secs]
    index_off = 12
    data_off = index_off + 16 * len(secs)
    index, payload, off = b'', b'', data_off
    for tag, ver, raw, n in secs:
        index += _st.pack('<4sIII', tag[::-1], off, n, ver); payload += raw; off += len(raw)
    return b'43DM' + _st.pack('<II', index_off, len(secs)) + index + payload

# Stock form: Ref_Shield on Vol_Shield bone with ATVL sphere.
M3_SHIELD = make_m3(['Root', 'Vol_Shield'], [('Ref_Head', 0), ('Ref_Shield', 1)], [(1, 1, 1.55)])
# Known-bad playtest form: point names only, no volume - passed the old
# string check, raised CActorShield in game.
M3_POINT_ONLY = make_m3(['Root', 'Vol_Shield'], [('Ref_Shield', 1), ('e_attachShield', 1)], [])
M3_WRONG_BONE = make_m3(['Root', 'AP_Shield'], [('Ref_Shield', 1)], [(1, 1, 1.55)])
M3_PLAIN = make_m3(['Root'], [('Ref_Head', 0)], [])
# Target attach volumes (MIS-CUSTOM-09): stock points, ATVL on Center+Target.
_TAV_BONES = ['Root', 'Vol_Center', 'Vol_Target', 'Ref_Overhead', 'Vol_Shield']
_TAV_POINTS = [('Ref_Origin', 0), ('Ref_Center', 1), ('Ref_Target', 2),
               ('Ref_Overhead', 3), ('Ref_Shield', 4)]
M3_TAV = make_m3(_TAV_BONES, _TAV_POINTS, [(1, 1, 1.2), (2, 1, 0.9), (4, 1, 2.2)])
M3_TAV_SHIELD_ONLY = make_m3(_TAV_BONES, _TAV_POINTS, [(4, 1, 2.2)])
M3_TAV_CENTER_ONLY = make_m3(_TAV_BONES, _TAV_POINTS, [(1, 1, 1.2)])
M3_TAV_TARGET_ONLY = make_m3(_TAV_BONES, _TAV_POINTS, [(2, 1, 0.9)])
M3_TAV_NO_POINTS = make_m3(['Root', 'Vol_Shield'], [('Ref_Head', 0), ('Ref_Shield', 1)], [(1, 1, 1.55)])
GD = 'Base.SC2Data\\GameData\\'


class Ctx:
    def __init__(self, brief_text, files=None, manifest=None, prev=None):
        self.dir = tempfile.mkdtemp()
        self._brief_text = brief_text
        if prev is not None:
            pdir = os.path.join(self.dir, 'prev')
            os.makedirs(os.path.join(pdir, 'StarSkillForge'))
            open(os.path.join(pdir, 'Design_Brief.md'), 'w').write(prev.get('brief', ''))
            for name, data in (prev.get('files') or {}).items():
                p = os.path.join(pdir, *name.replace('\\', '/').split('/'))
                os.makedirs(os.path.dirname(p), exist_ok=True)
                open(p, 'wb').write(data)
            self._brief_text = 'PREVIOUS_MISSION_BRIEF: %s\nPREVIOUS_MISSION_MAP: %s\n%s' % (
                os.path.join(pdir, 'Design_Brief.md'), pdir, brief_text)
        self.files = files or {}
        self.manifest = manifest or {}
        self.kind = 'mission'
        self.mi = {}
    def text(self, name):
        return self._brief_text if name == 'Design_Brief.md' else None
    def brief(self):
        d = {}
        for line in self._brief_text.splitlines():
            if ':' in line and line.split(':', 1)[0].isupper():
                d[line.split(':', 1)[0]] = line.split(':', 1)[1].strip()
        return d


def fails(fn, ctx):
    return [m for s, m in fn(ctx) if s == 'FAIL']


def loading_ctx(art, img=IMG_B, prev_img=IMG_A, extra=''):
    files = {'Assets\\Textures\\loading.dds': img}
    manifest = {'loading_screen': {'source': 'custom', 'path': 'Assets\\Textures\\loading.dds',
                                   'sha256': hashlib.sha256(img).hexdigest()}}
    prev = {'brief': 'LOADING_ART: new generated art\n',
            'files': {'Assets\\Textures\\loading.dds': prev_img,
                      'StarSkillForge\\manifest.json': json.dumps(
                          {'loading_screen': {'path': 'Assets\\Textures\\loading.dds',
                                              'sha256': hashlib.sha256(prev_img).hexdigest()}}).encode()}}
    return Ctx('LOADING_ART: %s\n%s' % (art, extra), files, manifest, prev)


def model_ctx(prov_lines, units, files=None, prev_units=None, prev_files=None):
    manifest = {'custom': []}
    for uid, base, imported in units:
        manifest['custom'].append({'kind': 'model', 'id': uid + 'Model', 'base': base, 'imported': imported})
        manifest['custom'].append({'kind': 'unit', 'id': uid, 'parent': 'PhotonCannon', 'model': uid + 'Model'})
    prev = None
    if prev_units is not None:
        pman = {'custom': []}
        for uid, base, imported in prev_units:
            pman['custom'].append({'kind': 'model', 'id': uid + 'Model', 'base': base, 'imported': imported})
            pman['custom'].append({'kind': 'unit', 'id': uid, 'parent': 'PhotonCannon', 'model': uid + 'Model'})
        pf = dict(prev_files or {})
        pf['StarSkillForge\\manifest.json'] = json.dumps(pman).encode()
        prev = {'brief': '', 'files': pf}
    return Ctx('\n'.join(prov_lines) + '\n', files or {}, manifest, prev)


NEW_PROV = 'MODEL_PROVENANCE: %s :: new :: composed from %s fragments :: silhouette and palette differ from sibling and previous custom objects'
cases = []


def case(name, cond):
    cases.append((name, bool(cond)))


def mutations(c):
    """Known-bad mutation of the known-good fixture (map-scope check coverage)."""
    def shield_attach_missing():
        mp = os.path.join(c, 'StarSkillForge', 'manifest.json')
        d = json.load(open(mp, encoding='utf-8'))
        for e in d.get('custom', []):
            if e.get('kind') == 'model' and e.get('id') == 'VSF_FixtureWardenModel':
                e['base'] = None
                e['imported'] = 'Assets\\Units\\VSF_FixtureWarden.m3'
        json.dump(d, open(mp, 'w', encoding='utf-8'))
        p = os.path.join(c, 'Assets', 'Units', 'VSF_FixtureWarden.m3')
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'wb').write(b'43DM Ref_Head Ref_Weapon')
    return {'shielded protoss imported model without shield attach': ('protoss_shield_attach', shield_attach_missing)}


def run_tests(ok):
    del cases[:]
    # ---- loading art (MIS-SD-05)
    good = 'new generated art for this mission :: shrine at dawn :: composition/colors distinct from the previous chapter: low horizon, teal and gold'
    case('loading new distinct good', not fails(R.loading_art_freshness, loading_ctx(good)))
    case('loading identical to previous undeclared bad',
         any('identical' in m for m in fails(R.loading_art_freshness, loading_ctx(good, img=IMG_A))))
    case('loading identical with story-fit reuse good',
         not fails(R.loading_art_freshness, loading_ctx(
             'reused generated art from the previous chapter :: same shrine',
             img=IMG_A, extra='LOADING_ART_REUSE: previous chapter :: %s\n' % JUST)))
    case('loading declared reuse without justification bad',
         any('story-fit' in m for m in fails(R.loading_art_freshness, loading_ctx(
             'reused generated art from the previous chapter', img=IMG_A,
             extra='LOADING_ART_REUSE: previous chapter :: fits\n'))))
    case('loading new without distinct composition/colors bad',
         any('distinct composition' in m for m in fails(R.loading_art_freshness, loading_ctx(
             'new generated art for this mission :: shrine at dawn'))))
    case('loading art not declared new bad',
         any('not declare the art new' in m for m in fails(R.loading_art_freshness, loading_ctx(
             'generated chapter art with characters and objective'))))
    case('loading art missing bad', len(fails(R.loading_art_freshness, Ctx('TITLE: x\n'))) == 1)
    # ---- model provenance / reuse (MIS-CUSTOM-07)
    case('model new provenance distinct good', not fails(R.model_reuse, model_ctx(
        [NEW_PROV % ('VSF_A', 'Colossus'), NEW_PROV % ('VSF_B', 'GreaterSpire')],
        [('VSF_A', 'Colossus', None), ('VSF_B', 'GreaterSpire', None)])))
    case('model provenance missing bad',
         any('MODEL_PROVENANCE' in m for m in fails(R.model_reuse, model_ctx(
             [], [('VSF_A', 'Colossus', None)]))))
    case('model shared base distinct objects undeclared bad',
         any('reuses a model look' in m for m in fails(R.model_reuse, model_ctx(
             [NEW_PROV % ('VSF_A', 'Colossus'), NEW_PROV % ('VSF_B', 'Colossus')],
             [('VSF_A', 'Colossus', None), ('VSF_B', 'Colossus', None)]))))
    case('model shared base with story-fit reuse good', not fails(R.model_reuse, model_ctx(
        [NEW_PROV % ('VSF_A', 'Colossus'),
         'MODEL_PROVENANCE: VSF_B :: reused :: same Colossus base as VSF_A :: twin shrines, story-fit: %s' % JUST,
         'MODEL_REUSE: VSF_B :: VSF_A model :: %s' % JUST],
        [('VSF_A', 'Colossus', None), ('VSF_B', 'Colossus', None)])))
    case('model declared reused without justification bad',
         any('story-fit justification' in m for m in fails(R.model_reuse, model_ctx(
             ['MODEL_PROVENANCE: VSF_A :: reused :: previous model :: looks similar enough to the old one here'],
             [('VSF_A', 'Colossus', None)]))))
    m3 = b'43DM same-model-bytes'
    case('model identical file hash vs previous mission undeclared bad',
         any('previous mission' in m for m in fails(R.model_reuse, model_ctx(
             [NEW_PROV % ('VSF_New', 'x')],
             [('VSF_New', None, 'Assets\\Units\\New.m3')],
             files={'Assets\\Units\\New.m3': m3},
             prev_units=[('VSF_Old', None, 'Assets\\Units\\Old.m3')],
             prev_files={'Assets\\Units\\Old.m3': m3}))))
    case('model identical file vs previous with story-fit good', not fails(R.model_reuse, model_ctx(
        ['MODEL_PROVENANCE: VSF_New :: reused :: VSF_Old model file :: returning shrine, story-fit: %s' % JUST,
         'MODEL_REUSE: VSF_New :: VSF_Old :: %s' % JUST],
        [('VSF_New', None, 'Assets\\Units\\New.m3')],
        files={'Assets\\Units\\New.m3': m3},
        prev_units=[('VSF_Old', None, 'Assets\\Units\\Old.m3')],
        prev_files={'Assets\\Units\\Old.m3': m3})))
    case('model new vs previous distinct good', not fails(R.model_reuse, model_ctx(
        [NEW_PROV % ('VSF_New', 'x')],
        [('VSF_New', None, 'Assets\\Units\\New.m3')],
        files={'Assets\\Units\\New.m3': b'43DM fresh-bytes'},
        prev_units=[('VSF_Old', None, 'Assets\\Units\\Old.m3')],
        prev_files={'Assets\\Units\\Old.m3': m3})))
    # ---- Protoss shield attach (MIS-CUSTOM-08)
    def shield_ctx(m3data, parent='PhotonCannon', shields=None):
        unit_xml = '<CUnit id="VSF_A" parent="%s">%s</CUnit>' % (
            parent, '<ShieldsMax value="%s"/>' % shields if shields is not None else '')
        files = {GD + 'UnitData.xml': ('<Catalog>%s</Catalog>' % unit_xml).encode(),
                 'Assets\\Units\\A.m3': m3data}
        manifest = {'custom': [
            {'kind': 'model', 'id': 'VSF_AModel', 'base': None, 'imported': 'Assets\\Units\\A.m3'},
            {'kind': 'unit', 'id': 'VSF_A', 'parent': parent, 'model': 'VSF_AModel'}]}
        return Ctx('', files, manifest)
    case('shield attach present good', not fails(R.protoss_shield_attach, shield_ctx(M3_SHIELD)))
    case('shield attach missing bad',
         any('dynamic shield attach' in m for m in fails(R.protoss_shield_attach, shield_ctx(M3_PLAIN))))
    case('shield point name without volume bad (playtest regression)',
         any('no attachment volume' in m for m in fails(R.protoss_shield_attach, shield_ctx(M3_POINT_ONLY))))
    case('shield volume on wrong bone bad',
         any('Vol_Shield bone' in m for m in fails(R.protoss_shield_attach, shield_ctx(M3_WRONG_BONE))))
    case('shield literal string without structure bad',
         bool(fails(R.protoss_shield_attach, shield_ctx(b'43DM e_attachShield Ref_Shield Vol_Shield'))))
    case('shieldless protoss clone exempt good',
         not fails(R.protoss_shield_attach, shield_ctx(M3_PLAIN, shields=0)))
    case('non-protoss imported model exempt good',
         not fails(R.protoss_shield_attach, shield_ctx(M3_PLAIN, parent='EvolutionChamber')))
    case('explicit shields on protoss race bad without attach',
         any('dynamic shield attach' in m for m in fails(R.protoss_shield_attach,
             shield_ctx(M3_PLAIN, parent='Immortal', shields=100))))
    # ---- target attach volumes (MIS-CUSTOM-09), any race
    case('tav center+target volumes good', not fails(R.custom_model_tav, shield_ctx(M3_TAV)))
    case('tav shield-only volume bad (playtest regression)',
         len(fails(R.custom_model_tav, shield_ctx(M3_TAV_SHIELD_ONLY))) == 2)
    case('tav center-only volume bad',
         any('Ref_Target' in m for m in fails(R.custom_model_tav, shield_ctx(M3_TAV_CENTER_ONLY))))
    case('tav target-only volume bad',
         any('Ref_Center' in m for m in fails(R.custom_model_tav, shield_ctx(M3_TAV_TARGET_ONLY))))
    case('tav missing stock points bad',
         len(fails(R.custom_model_tav, shield_ctx(M3_TAV_NO_POINTS))) == 4)
    case('tav non-protoss imported model also checked bad',
         bool(fails(R.custom_model_tav, shield_ctx(M3_TAV_SHIELD_ONLY, parent='EvolutionChamber'))))
    case('tav literal strings without structure bad',
         bool(fails(R.custom_model_tav, shield_ctx(b'43DM Ref_Center Ref_Target ATVL'))))
    dup = ('<Catalog><CActorModel id="VSF_AFxImpact"><Model value="PsiStorm"/>'
           '<On Terms="Effect.VSF_A.Start" Send="Create"/></CActorModel>'
           '<CActorModel id="VSF_BFxImpact"><Model value="PsiStorm"/>'
           '<On Terms="Effect.VSF_B.Start" Send="Create"/></CActorModel></Catalog>')
    case('fx duplicate lightning storm across custom abilities bad',
         any('identical impact FX' in m for st, m in R.fx_unique_findings(dup) if st == 'FAIL'))
    uniq = dup.replace('id="VSF_BFxImpact"><Model value="PsiStorm"',
                       'id="VSF_BFxImpact"><Model value="FeedbackImpact"')
    case('fx distinct impact models good',
         not [m for st, m in R.fx_unique_findings(uniq) if st == 'FAIL'])
    for name, cond in cases:
        ok(cond, 'asset reuse: %s' % name)
    return all(c for _, c in cases)


def main():
    results = []
    run_tests(lambda cond, msg: results.append((cond, msg)) or print(('PASS ' if cond else 'FAIL ') + msg))
    bad = [m for c, m in results if not c]
    print('selftest_asset_reuse: %d FAIL of %d' % (len(bad), len(results)))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
