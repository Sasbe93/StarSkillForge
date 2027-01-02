"""Known-good fixture for tools/selftest.py (not an example, not a design): small mission that passes every map check."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools', 'lib'))
from sc2forge.mission import MapProject

def make():
    m = MapProject('Selftest Fixture Basin', 96, 96, tileset='MarSaraEx2', kind='mission', seed=99)
    t = m.terrain; L, B, R, T = m.playable
    for r in (('rect', 0, 0, 96, B), ('rect', 0, T, 96, 96), ('rect', 0, 0, L, 96), ('rect', R, 0, 96, 96)): t.level(r, 0)   # shape_outline() below carves the organic ring
    t.level(('circle', 24, 72, 14), 2); t.level(('circle', 72, 24, 14), 2)
    t.ramp(34, 62, 6); t.ramp(62, 34, 5)
    t.level(('circle', 48, 48, 8), 2); t.ramp(42, 42, 7); t.ramp(54, 54, 4)
    t.level(t.blob(22, 20, 6, 0.2), 3); t.level(t.blob(74, 78, 6, 0.2), 3); t.level(('circle', 48, 80, 5), 3)
    t.roughen(0.25); t.noise_paint(1, 12, 0.5); t.noise_paint(4, 8, 0.6); t.paint(('circle', 24, 72, 12), 3, 0.9)
    m.player(1, 'Prot', 'Fixture Guard', start=(22.5, 73.5))
    m.computer(2, 'Terr', 'Fixture Raiders', start=(73.5, 22.5), ai='campaign')   # waves are budgeted (wave_budget)
    m.scripted(3, 'Terr', 'Fixture Watch', team=2, color=3)
    m.base((22.5, 73.5), 'NW', owner=1, workers=12)
    m.base((73.5, 22.5), 'SE', owner=2, workers=12)
    for typ,x,y in [('Barracks',66.5,16.5),('Factory',80.5,28.5),('Bunker',66.5,28.5),('Marine',68.5,26.5),('Marine',70.5,28.5),('Marauder',78.5,26.5),('Hellion',76.5,28.5)]:
        m.unit(typ,x,y,2)
    m.unit('SensorTower', 66.5, 30.5, 3, life=900)
    # custom content (check custom_content): a composed model, a buff, effects and an instant ability on a custom unit
    m.composed_model('VSF_FixtureWardenModel', 'Sentry', scale=1.0, tint=(120, 200, 255), attachments=[__import__('sc2forge.custom', fromlist=['Attach']).Attach('XelNagaHalo', 'Overhead', 0.5)])
    m.custom_behavior('VSF_FixtureSlow', 'Fixture Slow', 'Slowed by the fixture pulse.', duration=3, icon='Assets\\Textures\\btn-ability-protoss-forcefield-color.dds', move_speed=0.6, attack_speed=0.85)
    m.custom_effect('VSF_FixturePulseHit', 'apply_behavior', behavior='VSF_FixtureSlow')
    m.custom_effect('VSF_FixturePulse', 'enum_area', radius=4, effect='VSF_FixturePulseHit', filters='Ground;Player,Ally,Neutral,Missile,Dead')
    m.custom_ability('VSF_FixturePulseAbil', 'Fixture Pulse', 'Slows nearby enemy ground units.', 'VSF_FixturePulse',
                     icon='Assets\\Textures\\btn-ability-protoss-forcefield-color.dds', hotkey='E', energy=50, cooldown=10, novel='fixture only')
    m.custom_unit('VSF_FixtureWarden', 'Sentry', 'Fixture Warden', model='VSF_FixtureWardenModel', fields={'LifeMax': 120}, remove_abilities=['ForceField'],
                  abilities=['VSF_FixturePulseAbil'], buttons=[('VSF_FixturePulseAbil', 'VSF_FixturePulseAbil,Execute', 2, 3)], role='caster',
                  stats='life 120 (stock Sentry 40), armour stock, weapons stock, speed stock, cost stock; abilities: Force Field removed, Fixture Pulse added (fixture only)')
    # GEN-UPGRADE-01: the warden keeps the armor and shield upgrades of its stock parent, with the icon of every level
    why = 'Fixture Warden keeps the armor and shield upgrades of its stock parent Sentry'
    m.custom.override('CUpgrade', 'ProtossGroundArmors', why, ['<EffectArray Reference="Unit,VSF_FixtureWarden,LifeArmorLevel" Value="1"/>', '<EffectArray Reference="Unit,VSF_FixtureWarden,LifeArmor" Value="1"/>', '<AffectedUnitArray value="VSF_FixtureWarden"/>'], default=True)
    m.custom.override('CUpgrade', 'ProtossShields', why, ['<EffectArray Reference="Unit,VSF_FixtureWarden,ShieldArmorLevel" Value="1"/>', '<EffectArray Reference="Unit,VSF_FixtureWarden,ShieldArmor" Value="1"/>', '<AffectedUnitArray value="VSF_FixtureWarden"/>'], default=True)
    m.custom.override('CUpgrade', 'ProtossGroundWeapons', why.replace('armor and shield', 'weapon'), ['<AffectedUnitArray value="VSF_FixtureWarden"/>'], default=True)
    for n in (1, 2, 3):
        m.custom.override('CUpgrade', 'ProtossGroundArmorsLevel%d' % n, why, ['<EffectArray Operation="Set" Reference="Actor,VSF_FixtureWarden,LifeArmorIcon" Value="Assets\\Textures\\btn-upgrade-protoss-groundarmorlevel%d.dds"/>' % n])
        m.custom.override('CUpgrade', 'ProtossShieldsLevel%d' % n, why, ['<EffectArray Operation="Set" Reference="Actor,VSF_FixtureWarden,ShieldArmorIcon" Value="Assets\\Textures\\btn-upgrade-protoss-shieldslevel%d.dds"/>' % n])
    warden = m.unit('VSF_FixtureWarden', 26.0, 66.0, 1)
    m.tech(1, deny_units=['Stargate'], deny_upgrades=['WarpGateResearch'])
    m.tech(2, add_levels={'TerranInfantryWeaponsLevel1': 1})
    m.base((19.5, 41.5), 'SW'); m.base((76.5, 54.5), 'NE')
    m.shape_outline(inset=(3, 12), lobes=3)
    variety = ['AgriaDebris', 'AgriaDebrisLarge', 'AgriaShrub', 'AgriaUnderbrush', 'AgriaFoliage', 'AgriaCrops', 'AgriaTree',
               'Aiur_GroundCover', 'Aiur_Overgrowth', 'Aiur_Plantlife', 'Aiur_Temple_Inlay', 'Aiur_Temple_Bricks',
               'Aiur_Trees_Log_Small', 'Aiur_City_Weeds', 'ShakurasBrush', 'Shakuras_SmallBrush', 'Shakuras_SmallBrush_Windy',
               'Shakuras_TallGrass', 'Shakuras_TallGrass_Windy', 'BelShirAlienPlant', 'MarSaraBones', 'MarSaraCrack',
               'MarSaraGroundProps', 'MarSaraSkeletonSmall', 'ZergBonePileSmall', 'Tarsonis_Garden_Plant', 'Rock', 'RockSmall', 'AiurFoliage_Ex2', 'Aiur_Puddle', 'Aiur_Temple_GroundDecal', 'KorhalFlag']
    m.dress_edges(variety)
    m.decorate(variety[:14], 110, 'edges', min_dist=1.6, groups=(2, 5), max_type_share=0.15)
    m.decorate(variety[14:] + ['RockLarge'], 140, 'edges', min_dist=1.6, groups=(2, 5), max_type_share=0.15)
    m.decorate(variety, 170, 'open', min_dist=3.0, groups=(2, 5), max_type_share=0.15)
    cnt = m.counter('towers', 'Towers silenced', 1)
    cd = m.countdown('relief', 'Relief arrives in')
    field = m.area_buff('wardenfield', warden, 6, 'VSF_FixtureSlow', 2, interval=1.0)
    m.speaker('Fixture Speaker', 'DarkTemplar', 'am_michael', 'male', race='protoss', faction='nerazim',
              importance='major', age='adult', role='basin commander', fx='protoss', intro='briefing:the fixture speaker opens the briefing and names the basin')
    down = m.say('F02', 'DarkTemplar', 'Fixture Speaker', 'The warden fell. It will rise again at the gate.', delivery='emotion: calm')
    rv = m.revive('warden', warden, '30.0', 26.0, 62.0, 'Warden returns in', down, energy=50)
    tint = m.tint(warden, (200, 120, 255))
    line = m.say('F01', 'DarkTemplar', 'Fixture Speaker', 'This fixture line exists so the voice check has *real* speech (0.3) to measure.', delivery='emotion: calm, pace: steady')
    i1 = m.say('F03', 'DarkTemplar', 'Fixture Speaker', 'Raiders on the south-east plateau. Hold the basin.', delivery='emotion: urgent')
    i2 = m.say('F04', 'DarkTemplar', 'Fixture Speaker', 'Silence their sensor tower and the relief fleet can land.', delivery='emotion: calm')
    r1 = m.say('F05', 'DarkTemplar', 'Fixture Speaker', 'The tower is silent. Relief is inbound.', delivery='emotion: relieved')
    r2 = m.say('F06', 'DarkTemplar', 'Fixture Speaker', 'The raiders are scattering. The basin is ours.', delivery='emotion: calm')
    intro = m.cinematic('intro', [
        ('fade', 'in', 0.5),
        ('shot', 66.5, 30.5, 34.0, 45.0, 90.0, 0.1, 0.5),
        ('temp', 'scout', 'Marine', 2, 70.5, 26.5, 135.0, 66.5, 30.5),
        ('temp', 'scoutB', 'Marine', 2, 72.5, 28.5, 135.0, 68.5, 32.5),
        ('say', i1),
        ('shot', 40.0, 48.0, 28.0, 38.0, 100.0, 3.0, 0.5),
        ('anim', 'UnitFromId(%d)' % warden, 'Stand'),
        ('move', 'scout', 62.5, 34.5),
        ('attack', 'scoutB', 64.5, 36.5),
        ('temp', 'guard', 'Zealot', 1, 28.5, 68.5, 315.0, 32.5, 64.5),
        ('attack', 'guard', 38.5, 58.5),
        ('say', i2),
        ('shot', 22.5, 73.5, 30.0, 50.0, 90.0, 2.0, 0.5),
    ], home=(22.5, 73.5), role='intro')
    outro = m.cinematic('outro', [
        ('shot', 66.5, 30.5, 26.0, 40.0, 90.0, 0.1, 0.5),
        ('say', r2),
        ('code', 'vsf_Ping(Point(66.5, 30.5), 3.0);'),
        ('shot', 48.0, 48.0, 40.0, 50.0, 90.0, 3.0, 1.0),
    ], home=(22.5, 73.5), role='outro')
    # wave budget (MIS-DIFF-05): two raids per difficulty, Easy 40 % of Normal, rising to Brutal
    m.wave_phases({d: [('raid', 0, 600)] for d in (1, 2, 3, 4)})
    wt = m.wave_timeline('fixture', 'vsf_FixtureWave', {d: [(120, 2, [('Marine', a)], 'raid 1'), (240, 2, [('Marine', b)], 'raid 2')]
                                                        for d, (a, b) in {1: (2, 2), 2: (5, 5), 3: (6, 7), 4: (8, 8)}.items()}, 'false')
    m.mission_code('void vsf_FixtureWave (int p, string t, int n) {\n    UnitCreate(n, t, 0, p, Point(70.0, 20.0), 270.0);\n    vsf_Push(UnitLastCreatedGroup(), Point(22.0, 72.0));\n}\n' + wt['code'])
    m.mission_code('''
int vsf_objMain = c_invalidObjectiveId;
void vsf_MissionStart () {
    vsf_objMain = ObjectiveCreate(StringToText("Survive"), StringToText("Fixture objective."), c_objectiveStateActive, true);
    TechTreeUnitHelp(1, "VSF_FixtureWarden", true);
    TechTreeAbilityAllow(1, AbilityCommand("VSF_FixturePulseAbil", 0), true);
    %s
    HelpPanelAddTutorial(PlayerGroupSingle(1), StringToText("Fixture Warden"), StringToText("The Fixture Warden is listed in the help panel."), "", "", false);
    vsf_Ping(Point(66.5, 30.5), 5.0);
    TriggerExecute(TriggerCreate("vsf_WT_fixture"), false, false);
    %s
    %s
    %s
    %s
    %s
}
bool vsf_Expire_relief (bool testConds, bool runActions) {
    %s
    ObjectiveSetState(vsf_objMain, c_objectiveStateCompleted);
    %s
    %s
    GameOver(1, c_gameOverVictory, true, true);
    return true;
}''' % (intro, cnt['show'], cd['start']('600.0'), field['start'], rv['watch'], tint, cnt['set']('1'), r1 + '\n    ' + line, outro))
    m.easy_tier([2], share=0.3)
    m.set_loading_screen(title='Fixture Basin', tip='Hold the basin until help arrives.', body='Raiders close on the fixture basin while its warden waits for relief.')
    # GEN-ASSET-01: the custom warden gets its own button icon, wireframe, group icon, portrait, responses and death sound
    m.custom.override('CActorUnit', 'VSF_FixtureWarden', 'Fixture Warden own assets', [
        '<UnitIcon value="Assets\\Textures\\btn-unit-protoss-vsffixturewarden.dds"/>',
        '<HeroIcon value="Assets\\Textures\\btn-hero-protoss-vsffixturewarden.dds"/>',
        '<Wireframe><Image value="Assets\\Textures\\wireframe-protoss-vsffixturewarden.dds"/></Wireframe>',
        '<GroupIcon><Image value="Assets\\Textures\\wireframe-protoss-vsffixturewarden.dds"/></GroupIcon>',
        '<PortraitModel value="VSF_FixtureWardenPortrait"/>'] + [
        '<SoundArray index="%s" value="VSF_FixtureWarden_%s"/>' % (r, r) for r in ('Ready', 'What', 'Yes', 'Attack', 'Pissed')] + [
        '<DeathArray index="Normal" SoundLink="VSF_FixtureWarden_Death"/>'])
    _build = m.build

    def build(out_path, *a, **kw):
        res = _build(out_path, *a, **kw)
        _own_assets(out_path)
        return res
    m.build = build
    return m


def _own_assets(out_path):
    """Add the fixture's own asset files and their GameData entries to the built map and its components folder."""
    import io
    from PIL import Image, ImageDraw
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools', 'lib'))
    from sc2forge import mpq, reader

    def icon(size, wire=False):
        im = Image.new('RGBA', (size, size), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        k = size // 6
        if wire:
            d.ellipse((k, k, size - k, size - k), fill=(200, 200, 200, 255))
        else:
            d.ellipse((k, k, size - k, size - k), fill=(60, 120, 220, 255), outline=(230, 240, 255, 255), width=max(2, size // 16))
            d.ellipse((size // 3, size // 4, size // 2, size // 3), fill=(255, 255, 255, 230))
        import os, subprocess, tempfile
        with tempfile.TemporaryDirectory() as td:
            png, dds_path = os.path.join(td, 'a.png'), os.path.join(td, 'a.dds')
            im.save(png)
            subprocess.run(['convert', png, '-define', 'dds:compression=dxt5',
                            '-define', 'dds:mipmaps=0', dds_path], check=True)
            return open(dds_path, 'rb').read()

    B = chr(92)
    add = {'Assets\\Textures\\btn-unit-protoss-vsffixturewarden.dds': icon(76),
               'Assets\\Textures\\btn-hero-protoss-vsffixturewarden.dds': icon(76),
           'Assets\\Textures\\wireframe-protoss-vsffixturewarden.dds': icon(140, wire=True),
           'Assets\\Portraits\\Protoss\\VSF_FixtureWardenPortrait\\VSF_FixtureWardenPortrait.m3': b'MD34' + b'\0' * 64}
    roles = ('Ready', 'What', 'Yes', 'Attack', 'Pissed', 'Death')
    for r in roles:
        add['Assets\\Sounds\\Protoss\\VSF_FixtureWarden\\VSF_FixtureWarden_%s0.ogg' % r] = b'OggS' + b'\0' * 64
    head = '<?xml version="1.0" encoding="utf-8"?>\n<Catalog>\n'
    add['Base.SC2Data\\GameData\\FixtureSoundData.xml'] = (head + ''.join(
        '    <CSound id="VSF_FixtureWarden_%s">\n        <AssetArray File="Assets%sSounds%sProtoss%sVSF_FixtureWarden%sVSF_FixtureWarden_%s0.ogg"/>\n    </CSound>\n'
        % (r, B, B, B, B, r) for r in roles) + '</Catalog>\n').encode()
    files = reader.read_archive(out_path)
    files = {k.replace('/', B): v for k, v in files.items() if not k.strip('()').lower() in ('attributes', 'listfile', 'signature')}
    model_key = B.join(('Base.SC2Data', 'GameData', 'ModelData.xml'))
    portrait = ('    <CModel id="VSF_FixtureWardenPortrait">\n'
                '        <Model value="Assets' + B + 'Portraits' + B + 'Protoss' + B + 'VSF_FixtureWardenPortrait' + B
                + 'VSF_FixtureWardenPortrait.m3"/>\n    </CModel>\n')

    def add_portrait(existing):
        text = existing.decode('utf-8-sig') if existing else head + '</Catalog>\n'
        if '</Catalog>' in text:
            i = text.rfind('</Catalog>')
            text = text[:i] + portrait + text[i:]
        elif '<Catalog/>' in text or '<Catalog />' in text:
            text = text.replace('<Catalog/>', '<Catalog>\n' + portrait + '</Catalog>').replace(
                '<Catalog />', '<Catalog>\n' + portrait + '</Catalog>')
        else:
            raise ValueError('ModelData.xml has no closing Catalog element')
        return text.encode('utf-8')

    add[model_key] = add_portrait(files.get(model_key))
    files.update(add)
    mpq.write(out_path, files)
    comp = out_path[:-len('.SC2Map')] + '_components'
    if os.path.isdir(comp):
        for k, v in add.items():
            p = os.path.join(comp, *k.split(B))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            if k == model_key and os.path.isfile(p):
                with open(p, 'rb') as f:
                    v = add_portrait(f.read())
            with open(p, 'wb') as f:
                f.write(v)
