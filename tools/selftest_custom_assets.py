#!/usr/bin/env python3
"""Selftest for GEN-ASSET-01, GEN-UI-03 traits, GEN-UPGRADE-01 fit and GEN-UI-02 production blocks.

  python3 tools/selftest_custom_assets.py
Static only: does not prove the assets or the command cards in game."""
import copy, importlib.util, inspect, io, os, struct, subprocess, sys, tempfile
import xml.etree.ElementTree as ET
from PIL import Image

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
TOOLS = os.path.join(ROOT, 'tools')
sys.path[:0] = [os.path.join(TOOLS, 'checks'), os.path.join(TOOLS, 'lib'), TOOLS, os.path.join(ROOT, 'tests', 'fixtures')]
import checks_custom_assets as A
import checks_command_cards as C
import checks_upgrade_icons as U
from sc2forge import reader, mpq

B = chr(92)
UNIT = 'VSF_FixtureWarden'
ACTOR = 'Base.SC2Data' + B + 'GameData' + B + 'SelftestAssetActor.xml'


def cat(xml):
    return ('<Catalog>' + xml + '</Catalog>').encode()


def dds_img(im):
    import subprocess, tempfile, os
    with tempfile.TemporaryDirectory() as td:
        png, dds_path = os.path.join(td, 'a.png'), os.path.join(td, 'a.dds')
        im.save(png)
        subprocess.run(['convert', png, '-define', 'dds:compression=dxt5',
                        '-define', 'dds:mipmaps=0', dds_path], check=True)
        return open(dds_path, 'rb').read()


def dds(w, h, compressed=True, transparent=True):
    im = Image.new('RGBA', (w, h), (120, 90, 60, 255))
    if transparent:
        for y in range(h):
            for x in range(w // 2):
                im.putpixel((x, y), (0, 0, 0, 0))
    if compressed:
        import subprocess, tempfile, os
        with tempfile.TemporaryDirectory() as td:
            png, dds_path = os.path.join(td, 'a.png'), os.path.join(td, 'a.dds')
            im.save(png)
            subprocess.run(['convert', png, '-define', 'dds:compression=dxt5',
                            '-define', 'dds:mipmaps=0', dds_path], check=True)
            return open(dds_path, 'rb').read()
    flags = 0x1 | 0x2 | 0x4 | 0x1000 | 0x8
    header = struct.pack('<4s7I44x', b'DDS ', 124, flags, h, w, w * 4, 0, 0)
    header += struct.pack('<2I4s5I', 32, 0x41, b'\0\0\0\0', 32, 0x00ff0000, 0x0000ff00, 0x000000ff, 0xff000000)
    header += struct.pack('<4I4x', 0x1000, 0, 0, 0)
    assert len(header) == 128, len(header)
    return header + im.tobytes('raw', 'BGRA')


def actor_override(base, inner):
    f = dict(base)
    f[ACTOR] = cat('<CActorUnit id="%s">%s</CActorUnit>' % (UNIT, inner))
    return f


def model_ids(files):
    return {e.get('id') for e in ET.fromstring(files['Base.SC2Data' + B + 'GameData' + B + 'ModelData.xml'])}


def run_tests(ok):
    def exact(rule, name, rows, needle=None, count=None):
        fails = [m for s, m in rows if s == 'FAIL']
        if needle is None:
            good = not fails
        else:
            hits = [m for m in fails if needle in m]
            good = len(hits) == 1 if count is None else len(hits) == count
            if count is None:
                good = good and len(fails) == 1
        ok(good, '%s %s%s' % (rule, name, '' if good else ': ' + repr(fails[:6])))

    with tempfile.TemporaryDirectory() as tmp:
        mp = os.path.join(tmp, 'Fixture.SC2Map')
        spec = importlib.util.spec_from_file_location('asset_good_mission', os.path.join(ROOT, 'tests', 'fixtures', 'good_mission.py'))
        gm = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(gm)
        gm.make().build(mp)
        base = {k.replace('/', B): v for k, v in reader.read_archive(mp).items()}

        ok({'VSF_FixtureWardenModel', 'VSF_FixtureWardenPortrait'} <= model_ids(base),
           'GEN-ASSET-01 generated map keeps the unit model and adds its portrait model')
        exact('GEN-ASSET-01', 'generated map with own assets passes', A.check_files(base))

        def bad(name, files, needle, count=None):
            exact('GEN-ASSET-01', name, A.check_files(files), needle, count)

        wire = 'Assets' + B + 'Textures' + B + 'wireframe-protoss-vsffixturewarden.dds'
        icon = 'Assets' + B + 'Textures' + B + 'btn-unit-protoss-vsffixturewarden.dds'

        def with_file(path, data):
            f = dict(base)
            if data is None:
                f.pop(path, None)
            else:
                f[path] = data
            return f

        exact('GEN-ASSET-01', '140x140 DXT5 wireframe and group icon pass',
              A.check_files(with_file(wire, dds(140, 140, True))))
        raw = dds(140, 140, False)
        ok(len(raw) == 78528 and A.dds_info(raw) == (140, 140), 'GEN-ASSET-01 uncompressed wireframe fixture has the stock layout')
        bad('uncompressed wireframe fails', with_file(wire, raw), 'is not DXT5', 2)
        exact('GEN-ASSET-01', 'mis-sized shared wireframe reports wireframe',
              A.check_files(with_file(wire, dds(128, 128))), 'wireframe wireframe-protoss-vsffixturewarden.dds is 128x128, expected 140x140', 1)
        exact('GEN-ASSET-01', 'mis-sized shared wireframe reports group icon',
              A.check_files(with_file(wire, dds(128, 128))), 'group icon wireframe-protoss-vsffixturewarden.dds is 128x128, expected 140x140', 1)

        group = 'Assets' + B + 'Textures' + B + 'wireframe-protoss-fixturegroup.dds'
        f = actor_override(base, '<GroupIcon><Image value="%s"/></GroupIcon>' % group)
        f[group] = dds(140, 140)
        exact('GEN-ASSET-01', 'separate own group icon passes', A.check_files(f))
        f[group] = dds(76, 76)
        bad('separate group icon of wrong size fails', f, 'group icon wireframe-protoss-fixturegroup.dds is 76x76')

        bad('wireframe bound with ignored value form fails',
            actor_override(base, '<Wireframe value="%s"/><GroupIcon value="%s"/>' % (wire, wire)),
            'bound as <Wireframe value=', 1)
        bad('group icon bound with ignored value form fails',
            actor_override(base, '<GroupIcon value="%s"/>' % wire),
            'bound as <GroupIcon value=', 1)
        bad('stock button icon fails', actor_override(base, '<UnitIcon value="Assets%sTextures%sbtn-unit-zerg-hydralisk.dds"/>' % (B, B)),
            'button icon btn-unit-zerg-hydralisk.dds is not shipped')
        bad('removed wireframe fails', with_file(wire, None), 'wireframe wireframe-protoss-vsffixturewarden.dds is not shipped', 1)
        bad('wrong button icon size fails', with_file(icon, dds(64, 64)), 'is 64x64, expected 76x76')
        bad('opaque button icon fails', with_file(icon, dds(76, 76, True, False)), 'has no transparent background')
        backdrop = Image.new('RGBA', (76, 76), (40, 50, 70, 255))
        backdrop.putpixel((0, 0), (0, 0, 0, 0))
        bad('backdrop button icon fails', with_file(icon, dds_img(backdrop)), 'has no transparent background')
        bad('opaque wireframe fails', with_file(wire, dds(140, 140, True, False)), 'has no transparent background', 2)
        colour = Image.new('RGBA', (140, 140), (0, 0, 0, 0))
        for y in range(140):
            for x in range(35, 70):
                colour.putpixel((x, y), (220, 30, 30, 255))
            for x in range(70, 105):
                colour.putpixel((x, y), (30, 200, 220, 255))
        bad('full-colour wireframe fails', with_file(wire, dds_img(colour)), 'not a stock wireframe', 2)
        bad('stock portrait fails', actor_override(base, '<PortraitModel value="HydraliskPortrait"/>'),
            'portrait model HydraliskPortrait is a stock portrait')

        stock = A.load_stock(A.Cat())[1]
        hyd = stock['actors']['Hydralisk']
        f = actor_override(base, '<SoundArray index="Ready" value="%s"/>' % hyd.get('s_Ready', 'QueenReady'))
        rows = A.check_files(f)
        if hyd.get('s_Ready'):
            exact('GEN-ASSET-01', 'stock selection response fails', rows, 'selection responses use stock sounds (Ready=')
        else:
            queen = stock['actors']['Queen'].get('s_What')
            exact('GEN-ASSET-01', 'stock selection response fails',
                  A.check_files(actor_override(base, '<SoundArray index="What" value="%s"/>' % queen)),
                  'selection responses use stock sounds (What=')
        bad('missing selection response fails', actor_override(base, '<SoundArray index="Pissed" removed="1"/>'),
            'selection responses Pissed have no sound')
        bad('stock death sound fails', actor_override(base, '<DeathArray index="Normal" SoundLink="ArbiterMP_DeathExplosion"/>'),
            'death sound ArbiterMP_DeathExplosion is the death sound of the stock unit ArbiterMP')
        bad('missing death sound fails', actor_override(base, '<DeathArray index="Normal" removed="1"/>'), 'no death sound is set')

        def strip_string(prefix):
            f = dict(base)
            for n, b in f.items():
                if n.lower().endswith('gamestrings.txt'):
                    lines = b.decode('utf-8-sig').splitlines()
                    f[n] = ('\n'.join(l for l in lines if not any(l.startswith(p + UNIT + '=') for p in prefix))).encode()
            return f
        bad('missing name fails', strip_string(('Unit/Name/',)), 'no Name string')
        bad('missing description fails', strip_string(('Unit/Description/', 'Button/Tooltip/')), 'no tooltip or description string')

        # A building built from the same own assets.
        own = next(e for n, b in base.items() if n.startswith('Base.SC2Data' + B + 'GameData') and n.endswith('.xml')
                   for e in ET.fromstring(b) if e.tag == 'CActorUnit' and e.get('id') == UNIT and e.find('UnitIcon') is not None)

        def building(fields):
            f = dict(base)
            ua = ET.Element('CActorUnit', {'id': 'VSF_FixtureTower', 'unitName': 'VSF_FixtureTower'})
            for ch in list(own):
                if ch.tag in ('UnitIcon', 'HeroIcon', 'Wireframe', 'GroupIcon', 'PortraitModel', 'SoundArray', 'DeathArray'):
                    ua.append(copy.deepcopy(ch))
            unit = ('<CUnit id="VSF_FixtureTower" parent="Zergling"><FlagArray index="Structure" value="1"/>'
                    + ('<Footprint value="Footprint2x2"/>' if 'Footprint' in fields else '') + '</CUnit>')
            for tag in ('PlacementModel', 'BuildModel'):
                if tag in fields:
                    ET.SubElement(ua, tag, {'value': 'VSF_FixtureWardenModel'})
            # The tower has its own images; custom entities never share icon or wireframe files.
            from PIL import ImageDraw
            for ch in list(ua):
                if ch.tag not in ('UnitIcon', 'HeroIcon', 'Wireframe', 'GroupIcon'):
                    continue
                target = ch if ch.get('value') else ch.find('Image')
                if target is None:
                    continue
                size = 76 if ch.tag in ('UnitIcon', 'HeroIcon') else 140
                im = Image.new('RGBA', (size, size), (0, 0, 0, 0))
                k = size // 5
                fill = (170, 80, 200, 255) if size == 76 else (225, 225, 225, 255)
                ImageDraw.Draw(im).rectangle((k, k, size - k, size - k), fill=fill)
                path = 'Assets' + B + 'Textures' + B + 'tower-' + ch.tag.lower() + '-own.dds'
                f[path] = dds_img(im)
                target.set('value', path)
            f['Base.SC2Data' + B + 'GameData' + B + 'SelftestTower.xml'] = cat(unit + ET.tostring(ua, encoding='unicode'))
            for n in list(f):
                if n.lower().endswith('gamestrings.txt'):
                    f[n] = f[n] + b'\nUnit/Name/VSF_FixtureTower=Fixture Tower\nUnit/Description/VSF_FixtureTower=A fixture building.\n'
            return f

        allf = ('PlacementModel', 'BuildModel', 'Footprint')
        exact('GEN-ASSET-01', 'building with placement, construction model and footprint passes', A.check_files(building(allf)))
        for tag, msg in (('PlacementModel', 'no placement model'), ('BuildModel', 'no construction model'), ('Footprint', 'no footprint')):
            bad('building without %s fails' % tag, building(tuple(x for x in allf if x != tag)), msg)

        hidden = dict(base)
        hidden['Base.SC2Data' + B + 'GameData' + B + 'SelftestHidden.xml'] = cat(
            '<CUnit id="VSF_HiddenHelper"><FlagArray index="NoDraw" value="1"/><FlagArray index="Unselectable" value="1"/></CUnit>'
            '<CUnit id="Hydralisk"><LifeMax value="100"/></CUnit>')
        exact('GEN-ASSET-01', 'hidden helper and modified stock unit are not judged', A.check_files(hidden))

        def projectile(flags='', actor='CActorMissile'):
            f = dict(base)
            f['Base.SC2Data' + B + 'GameData' + B + 'SelftestProjectile.xml'] = cat(
                '<CUnit id="VSF_Shot" parent="MISSILE">' + flags + '</CUnit>'
                '<' + actor + ' id="VSF_Shot" unitName="VSF_Shot"/>')
            return f
        exact('GEN-ASSET-01', 'unselectable projectile with a missile actor is not judged', A.check_files(projectile()))
        for label, f in (
            ('selectable projectile', projectile('<FlagArray index="Unselectable" value="0"/>')),
            ('non-missile derived from projectile template', projectile('<FlagArray index="Missile" value="0"/>')),
            ('projectile with a unit actor', projectile(actor='CActorUnit'))):
            fails = [m for s, m in A.check_files(f) if s == 'FAIL']
            ok(any('VSF_Shot:' in m and 'no button icon' in m for m in fails) or
               (label == 'non-missile derived from projectile template' and any('VSF_Shot:' in m for m in fails)),
               'GEN-ASSET-01 ' + label + ' still fails' + ('' if fails else ': no failures'))
        noactor = dict(base)
        noactor['Base.SC2Data' + B + 'GameData' + B + 'SelftestHidden.xml'] = cat('<CUnit id="VSF_NoActor" parent="Hydralisk"/>')
        bad('custom unit without actor fails', noactor, 'VSF_NoActor: custom unit has no unit actor')
        broken = dict(base)
        broken[ACTOR] = b'<Catalog>'
        bad('broken XML fails', broken, 'GameData XML does not parse')

        borrowed = actor_override(base, '<PortraitModel value="HydraliskPortrait"/>')
        note = 'CUSTOM_ASSET_OK: %s/PortraitModel :: the unit is a Hydralisk variant that keeps the original portrait' % UNIT
        rows = A.check_files(borrowed, [note])
        ok(not [m for s, m in rows if s == 'FAIL'] and any(s == 'PASS' and 'exempt by design note' in m for s, m in rows),
           'GEN-ASSET-01 documented exception passes')
        exact('GEN-ASSET-01', 'exception for another unit does not exempt',
              A.check_files(borrowed, [note.replace(UNIT, 'VSF_Other')]), 'is a stock portrait')
        exact('GEN-ASSET-01', 'exception for another asset does not exempt',
              A.check_files(borrowed, [note.replace('/PortraitModel', '/UnitIcon')]), 'is a stock portrait')
        exact('GEN-ASSET-01', 'exception without a reason does not exempt',
              A.check_files(borrowed, ['CUSTOM_ASSET_OK: %s/PortraitModel ::' % UNIT]), 'is a stock portrait')

        out = os.path.join(tmp, 'Borrowed.SC2Map')
        mpq.write(out, {k: v for k, v in borrowed.items() if k.strip('()').lower() not in ('attributes', 'listfile', 'signature')})
        tool = os.path.join(TOOLS, 'checks', 'checks_custom_assets.py')
        g = subprocess.run([sys.executable, tool, mp], capture_output=True, text=True)
        b = subprocess.run([sys.executable, tool, out], capture_output=True, text=True)
        good = g.returncode == 0 and b.returncode == 1 and 'HydraliskPortrait is a stock portrait' in b.stdout
        ok(good, 'GEN-ASSET-01 command line accepts the good map and fails the mutated map'
           + ('' if good else ': ' + (g.stdout + b.stdout + b.stderr)[-500:]))

    trait_tests(ok, exact)
    production_tests(ok, exact)
    upgrade_tests(ok)

    import checks as CK, check_mod as CM
    ok('custom_unit_assets' in CK.REGISTRY, 'GEN-ASSET-01 is wired into the map checks')
    ok('CCA.check_files' in inspect.getsource(CM.run), 'GEN-ASSET-01 is called by check_mod.py')


def trait_fixture(trait='upgrade', mode='direct', row=1, kind='Passive'):
    u = 'VSF_TraitUnit'
    body = ''
    links = ''
    face = 'VSF_Info'
    behavior = ''
    req = ''
    if trait == 'upgrade':
        body += '<CUpgrade id="VSF_ResilientShell"><EffectArray Reference="Unit,%s,LifeMax" Value="20"/><AffectedUnitArray value="%s"/></CUpgrade>' % (u, u)
        ident = 'VSF_ResilientShell'
    elif trait == 'jump':
        body += '<CBehaviorJump id="VSF_Leap"/>'
        links = '<BehaviorArray Link="VSF_Leap"/>'
        ident = 'VSF_Leap'
    elif trait == 'timed':
        body += '<CBehaviorBuff id="VSF_TimedLife"><Duration value="10"/></CBehaviorBuff>'
        links = '<BehaviorArray Link="VSF_TimedLife"/>'
        ident = 'VSF_TimedLife'
    elif trait == 'periodic':
        body += ('<CEffectDamage id="VSF_AuraHit"><Amount value="1"/></CEffectDamage>'
                 '<CBehaviorBuff id="VSF_Aura"><InfoFlags index="Hidden" value="1"/><Period value="1"/>'
                 '<PeriodicEffect value="VSF_AuraHit"/></CBehaviorBuff>')
        links = '<BehaviorArray Link="VSF_Aura"/>'
        ident = 'VSF_Aura'
    else:
        ident = ''
    if mode == 'direct':
        if trait == 'upgrade':
            face = ident
        else:
            behavior = ident
    elif mode == 'chain':
        target = 'VSF_Unrelated' if trait == 'unrelated' else ident
        body += ('<CRequirementCountUpgrade id="VSF_Count"><Count Link="%s"/></CRequirementCountUpgrade>'
                 '<CRequirement id="VSF_Has"><NodeArray index="Use" Link="VSF_Count"/></CRequirement>'
                 '<CValidatorPlayerRequirement id="VSF_V"><Value value="VSF_Has"/></CValidatorPlayerRequirement>'
                 '<CValidatorCombine id="VSF_Both"><CombineArray value="VSF_V"/></CValidatorCombine>'
                 '<CBehaviorBuff id="VSF_CarrierTrait"><InfoFlags index="Hidden" value="1"/>'
                 '<DisableValidatorArray value="VSF_Both"/></CBehaviorBuff>') % target
        behavior = 'VSF_CarrierTrait'
    elif mode == 'requirement':
        body += ('<CRequirementCountBehavior id="VSF_Count"><Count Link="%s"/></CRequirementCountBehavior>'
                 '<CRequirement id="VSF_Has"><NodeArray index="Show" Link="VSF_Count"/></CRequirement>') % ident
        req = 'VSF_Has'
        behavior = 'VSF_SomethingElse'
    elif mode == 'reverse':
        body += '<CBehaviorBuff id="VSF_ShellCarrier"><InfoFlags index="Hidden" value="1"/></CBehaviorBuff>'
        body = body.replace('<AffectedUnitArray', '<EffectArray Reference="Behavior,VSF_ShellCarrier,Modification" Value="1"/><AffectedUnitArray')
        behavior = 'VSF_ShellCarrier'
    elif mode == 'button':
        behavior = 'VSF_UnrelatedBehavior'
        face = 'VSF_DeclaredInfo'
        body += '<CUpgrade id="VSF_OtherUpgrade"><AffectedUnitArray value="VSF_NoSuchUnit"/></CUpgrade>'
    button = ''
    if mode != 'none':
        attrs = ' Face="%s" Type="%s" Row="%d" Column="0"' % (face, kind, row)
        if behavior:
            attrs += ' Behavior="%s"' % behavior
        if req:
            attrs += ' Requirements="%s"' % req
        button = '<LayoutButtons%s/>' % attrs
    unit = '<CUnit id="%s">%s<CardLayouts index="0">%s</CardLayouts></CUnit>' % (u, links, button)
    return {'Base.SC2Data/GameData/UnitData.xml': cat(body + unit)}


def trait_tests(ok, exact):
    def run(name, files, needle=None, notes=''):
        rows = [r for r in C.check_files(files, notes) if 'GEN-UI-03' in r[1]]
        exact('GEN-UI-03', name, rows, needle)

    for trait, ident in (('upgrade', 'VSF_ResilientShell'), ('jump', 'VSF_Leap'), ('timed', 'VSF_TimedLife'), ('periodic', 'VSF_Aura')):
        run(trait + ' with a passive button passes', trait_fixture(trait, 'direct'))
        run(trait + ' without a passive button fails', trait_fixture(trait, 'none'), ident + ' is a unit trait without a passive info button')
    run('passive button linked through behaviour, validators and requirements passes', trait_fixture('upgrade', 'chain'))
    run('passive button requirement referring to a behaviour passes', trait_fixture('jump', 'requirement'))
    run('passive button for a behaviour modified by the upgrade passes', trait_fixture('upgrade', 'reverse'))
    run('unrelated passive button does not explain an upgrade', trait_fixture('upgrade', 'button'),
        'VSF_ResilientShell is a unit trait without a passive info button')
    run('active button does not replace a passive button', trait_fixture('upgrade', 'direct', kind='AbilCmd'),
        'VSF_ResilientShell is a unit trait without a passive info button')
    rows = C.check_files(trait_fixture('upgrade', 'chain', row=2))
    ok(sum(s == 'FAIL' and 'passive info button VSF_Info for custom upgrade VSF_ResilientShell is in Row 2' in m for s, m in rows) == 1,
       'GEN-UI-03 linked passive button in the bottom row fails: %r' % (rows,))
    run('declared script trait with its button passes', trait_fixture('none', 'button'),
        notes='PASSIVE_ABILITY: VSF_TraitUnit :: ScriptRegeneration :: VSF_DeclaredInfo')
    run('declared script trait without its button fails', trait_fixture('none', 'button'),
        'ScriptRegeneration has no matching passive command-card button',
        notes='PASSIVE_ABILITY: VSF_TraitUnit :: ScriptRegeneration :: VSF_MissingInfo')
    missing = trait_fixture('jump', 'none')
    note = 'PASSIVE_OK: VSF_TraitUnit/VSF_Leap :: the jump is shown by the unit tutorial prompt'
    run('trait exception passes', missing, notes=note)
    run('trait exception for another unit fails', missing, 'VSF_Leap is a unit trait',
        notes=note.replace('VSF_TraitUnit/', 'VSF_Other/'))

    f = trait_fixture('none', 'none')
    k = next(iter(f))
    f[k] = f[k].replace(b'</Catalog>', b'<CUpgrade id="VSF_Unused"><AffectedUnitArray value="VSF_Someone"/></CUpgrade></Catalog>')
    run('upgrade that does not affect the unit needs no button', f)


def production_tests(ok, exact):
    import selftest_command_cards as S

    def check(name, positions, expected=None, declaration=None, kind='CAbilTrain'):
        f = S.fixture(positions, declaration=declaration)
        f = {n: (b.replace(b'CAbilTrain', kind.encode()) if kind != 'CAbilTrain' else b) for n, b in f.items()}
        rows = C.check_files(f)
        blocks = [m for s, m in rows if s == 'FAIL' and 'balanced block' in m]
        if expected is None:
            good = not blocks and not any(s == 'FAIL' for s, _ in rows)
        else:
            good = len(blocks) == 1 and expected in blocks[0]
        ok(good, 'GEN-UI-02 production block: %s%s' % (name, '' if good else ': ' + repr(rows[:8])))

    layouts = {1: (1, 0, 0), 2: (2, 0, 0), 3: (2, 1, 0), 4: (2, 2, 0), 5: (3, 2, 0), 6: (3, 3, 0),
               8: (4, 4, 0), 9: (5, 4, 0), 10: (5, 5, 0), 11: (5, 5, 1), 13: (5, 5, 3)}
    for n, counts in layouts.items():
        pos = [(r, c) for r, k in enumerate(counts) for c in range(k)]
        check('%d buttons as %s pass' % (n, '+'.join(map(str, counts))), pos)
    five = [(0, c) for c in range(5)]
    check('five buttons in the first row fail', five, '5 production/build buttons are laid out as 5')
    check('build card with eight buttons as 5+3 fails', [(0, c) for c in range(5)] + [(1, c) for c in range(3)],
          '8 production/build buttons are laid out as 5+3', kind='CAbilBuild')
    check('warp training card in one row fails', [(0, 0), (0, 1), (0, 2)],
          '3 production/build buttons are laid out as 3', kind='CAbilWarpTrain')
    check('eleven buttons do not leave the second row early', [(0, c) for c in range(5)] + [(1, c) for c in range(4)] + [(2, 0), (2, 1)],
          '11 production/build buttons are laid out as 5+4+2')
    check('research buttons are not production buttons', five, kind='CAbilResearch')

    # Player 1 sees the first five units; player 2 sees another four. Shared slots keep both views balanced.
    decl = {'players': {'1': {'hidden_units': ['VSF_Unit6']}, '2': {'hidden_units': ['VSF_Unit4', 'VSF_Unit5']}}}
    pos = [(0, 0), (0, 1), (1, 0), (0, 2), (1, 1), (1, 2)]
    f = S.fixture(pos, declaration=decl)
    rows = C.check_files(f)
    blocks = [m for s, m in rows if s == 'FAIL' and 'balanced block' in m]
    ok(len(blocks) == 1 and 'player/hero 2' in blocks[0] and '4 production/build buttons' in blocks[0],
       'GEN-UI-02 production block: only the player with an unbalanced view fails: %r' % (blocks,))

    f = S.fixture([(0, 0), (0, 1), (1, 0), (0, 0), (0, 1), (1, 0)],
           declaration={'players': {'1': {'hidden_units': ['VSF_Unit4', 'VSF_Unit5', 'VSF_Unit6']},
                                    '2': {'hidden_units': ['VSF_Unit1', 'VSF_Unit2', 'VSF_Unit3']}}})
    check_rows = C.check_files(f)
    ok(not [m for s, m in check_rows if s == 'FAIL'],
       'GEN-UI-02 production block: different players may share the same balanced slots: %r' % (check_rows,))

    f = S.fixture(five)
    rows = C.check_files(f, 'COMMAND_CARD_OK: VSF_Shared/0 :: this card deliberately mirrors a fixed tutorial layout')
    ok(any(s == 'PASS' and 'documented exception' in m for s, m in rows) and not any(s == 'FAIL' and 'balanced block' in m for s, m in rows),
       'GEN-UI-02 production block: documented exception passes')
    rows = C.check_files(f, 'COMMAND_CARD_OK: VSF_Other/0 :: this card deliberately mirrors a fixed tutorial layout')
    ok(sum(s == 'FAIL' and 'balanced block' in m for s, m in rows) == 1,
       'GEN-UI-02 production block: exception for another card fails')

    stock = {'Base.SC2Data/GameData/UnitData.xml': cat('<CUnit id="Barracks"><LifeMax value="1100"/></CUnit>')}
    rows = C.check_files(stock, availability={'players': {'2': {'hidden_units': ['Ghost']}}})
    ok(not any('balanced block' in m for _, m in rows), 'GEN-UI-02 production block: unchanged stock Barracks is not judged')

    mixed = [{'Face': 'VSF_A%d' % i, 'Type': 'AbilCmd', '_tag': 'CAbilTrain', 'Row': str(r), 'Column': str(c)}
             for i, (r, c) in enumerate([(0, 0), (0, 1), (1, 0)])]
    mixed.append({'Face': 'VSF_Active', 'Type': 'AbilCmd', '_tag': 'CAbilEffectInstant', 'Row': '2', 'Column': '0'})
    rows = C.check_card_layout(mixed, {'all players': None}, block_layout=True)
    ok([(k, m.split(' ')[1]) for k, _, m in rows] == [('gap', 'VSF_Active')],
       'GEN-UI-02 production block: other buttons below the block are still reported: %r' % (rows,))


def upgrade_tests(ok):
    T = 'Assets' + B + 'Textures' + B
    icons = {
        'ZergMeleeWeapons': 'btn-upgrade-zerg-meleeattacks-level0.dds',
        'ZergMissileWeapons': 'btn-upgrade-zerg-missileattacks-level0.dds',
        'ZergFlyerWeapons': 'btn-upgrade-zerg-airattacks-level0.dds',
        'ZergGroundArmors': 'btn-upgrade-zerg-groundcarapace-level0.dds',
        'ZergFlyerArmors': 'btn-upgrade-zerg-flyercarapace-level0.dds',
        'ProtossGroundWeapons': 'btn-upgrade-protoss-groundweaponslevel0.dds',
        'ProtossAirWeapons': 'btn-upgrade-protoss-airweaponslevel0.dds',
        'ProtossGroundArmors': 'btn-upgrade-protoss-groundarmorlevel0.dds',
        'ProtossAirArmors': 'btn-upgrade-protoss-airarmorlevel0.dds',
        'TerranInfantryWeapons': 'btn-upgrade-terran-infantryweaponslevel0.dds',
        'TerranInfantryArmors': 'btn-upgrade-terran-infantryarmorlevel0.dds',
        'TerranVehicleWeapons': 'btn-upgrade-terran-vehicleweaponslevel0.dds',
        'TerranVehicleArmors': 'btn-upgrade-terran-vehicleplatinglevel0.dds',
        'TerranShipWeapons': 'btn-upgrade-terran-shipweaponslevel0.dds',
        'TerranShipArmors': 'btn-upgrade-terran-shipplatinglevel0.dds',
        'ZB': 'btn-armor-zerg-building.dds',
        'TB': 'btn-upgrade-terran-buildingarmor.dds',
        'PB': 'btn-armor-protoss-buildingplating.dds',
    }

    def fit(parent, weapon, armor, melee=False, notes=()):
        xml = ('<CEffectDamage id="VSF_FitHit"><Amount value="5"/></CEffectDamage>'
               '<CWeaponLegacy id="VSF_FitWeapon"><Effect value="VSF_FitHit"/><Icon value="%s%s"/>%s</CWeaponLegacy>'
               '<CUnit id="VSF_FitUnit" parent="%s"><WeaponArray index="0" Link="VSF_FitWeapon"/><WeaponArray index="1" removed="1"/></CUnit>'
               '<CActorUnit id="VSF_FitUnit" unitName="VSF_FitUnit"><LifeArmorIcon value="%s%s"/></CActorUnit>') % (
                   T, icons[weapon], '<Options index="Melee" value="%d"/>' % (1 if melee else 0), parent, T, icons[armor])
        files = {'Base.SC2Data' + B + 'GameData' + B + 'Fit.xml': cat(xml)}
        c = U.Cat()
        c.load_stock()
        c.load_files(files)
        c.local_units = {'VSF_FitUnit'}
        rows, n = U.fit_findings(c, files, list(notes))
        return rows, n, files

    cases = [
        ('Zergling', 'ZergMeleeWeapons', 'ZergGroundArmors', True),
        ('Hydralisk', 'ZergMissileWeapons', 'ZergGroundArmors', False),
        ('Mutalisk', 'ZergFlyerWeapons', 'ZergFlyerArmors', False),
        ('Zealot', 'ProtossGroundWeapons', 'ProtossGroundArmors', True),
        ('Carrier', 'ProtossAirWeapons', 'ProtossAirArmors', False),
        ('Marine', 'TerranInfantryWeapons', 'TerranInfantryArmors', False),
        ('SiegeTank', 'TerranVehicleWeapons', 'TerranVehicleArmors', False),
        ('VikingFighter', 'TerranShipWeapons', 'TerranShipArmors', False),
        ('SpineCrawler', 'ZergMissileWeapons', 'ZB', False),
        ('PhotonCannon', 'ProtossGroundWeapons', 'PB', False),
    ]
    for parent, w, a, melee in cases:
        rows, n, _ = fit(parent, w, a, melee)
        ok(not rows and n == 2, 'GEN-UPGRADE-01 fit: %s type with matching icons passes%s' % (parent, '' if not rows and n == 2 else ': %r' % (rows,)))

    bads = [
        ('melee Zerg with ranged icon', ('Zergling', 'ZergMissileWeapons', 'ZergGroundArmors', True), 'use the ZergMeleeWeapons line'),
        ('ranged Zerg with melee icon', ('Hydralisk', 'ZergMeleeWeapons', 'ZergGroundArmors', False), 'use the ZergMissileWeapons line'),
        ('flying Zerg with ground weapon icon', ('Mutalisk', 'ZergMissileWeapons', 'ZergFlyerArmors', False), 'use the ZergFlyerWeapons line'),
        ('weapon icon of another race', ('Marine', 'ProtossGroundWeapons', 'TerranInfantryArmors', False), 'use the TerranInfantryWeapons line'),
        ('ground unit with air armor', ('Zealot', 'ProtossGroundWeapons', 'ProtossAirArmors', False), 'armor line; use the ProtossGroundArmors line'),
        ('flying unit with ground armor', ('Carrier', 'ProtossAirWeapons', 'ProtossGroundArmors', False), 'armor line; use the ProtossAirArmors line'),
        ('building with unit armor', ('SpineCrawler', 'ZergMissileWeapons', 'ZergGroundArmors', False), 'buildings use the stock building armor icon'),
        ('building with armor of another race', ('SpineCrawler', 'ZergMissileWeapons', 'TB', False), 'building armor icon'),
        ('unit with building armor', ('Marine', 'TerranInfantryWeapons', 'TB', False), 'is not a building'),
    ]
    for name, args, needle in bads:
        rows, n, _ = fit(*args)
        f = [m for s, m in rows if s == 'FAIL']
        ok(len(f) == 1 and needle in f[0], 'GEN-UPGRADE-01 fit: %s fails%s' % (name, '' if len(f) == 1 and needle in f[0] else ': %r' % (rows,)))

    args = ('Zergling', 'ZergMissileWeapons', 'ZergGroundArmors', True)
    rows, _, files = fit(*args, notes=['UPGRADE_ICON_OK: VSF_FitWeapon :: the weapon is displayed as a special ranged mutation'])
    ok(len(rows) == 1 and rows[0][0] == 'PASS', 'GEN-UPGRADE-01 fit: documented exception passes')
    rows, _, _ = fit(*args, notes=['UPGRADE_ICON_OK: VSF_Other :: the weapon is displayed as a special ranged mutation'])
    ok(len(rows) == 1 and rows[0][0] == 'FAIL', 'GEN-UPGRADE-01 fit: exception for another id fails')
    rows = U.check_files(files)
    ok(sum(s == 'FAIL' and 'use the ZergMeleeWeapons line' in m for s, m in rows) == 1,
       'GEN-UPGRADE-01 fit: the main upgrade check reports a mismatched line')


def mutations(c, sub, rewrite):
    p = os.path.join(c, 'Base.SC2Data', 'GameData', 'SelftestAssetMutation.xml')

    def broken():
        with open(p, 'wb') as f:
            f.write(cat('<CActorUnit id="%s"><PortraitModel value="HydraliskPortrait"/></CActorUnit>' % UNIT))
    return {'custom unit uses a stock portrait': ('custom_unit_assets', broken)}


if __name__ == '__main__':
    res = []

    def ok(c, m):
        res.append(bool(c))
        print(('PASS ' if c else 'FAIL ') + m, flush=True)

    run_tests(ok)
    print('%d/%d passed' % (sum(res), len(res)))
    sys.exit(0 if all(res) else 1)
