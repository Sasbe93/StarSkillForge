"""Selftest for owner-only range indicators and their documented exceptions (GEN-RANGE-01)."""
import json, os, runpy, subprocess, sys, tempfile
import xml.etree.ElementTree as ET
from unittest import mock

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path[:0] = [os.path.join(ROOT, 'tools', p) for p in ('', 'checks', 'lib')]
import checks_range_indicators as R
from sc2forge import reader, mpq
from sc2forge.custom import Catalog

results = []
OWN = ''.join('<Filter index="%s" value="1"/>' % g for g in ('Ally', 'Neutral', 'Enemy'))
LIFE = '<On Terms="Behavior.VSF_Aura.On" Send="Create"/><On Terms="Behavior.VSF_Aura.Off" Send="Destroy"/>'
SELECTED = '<On Terms="SelectionLocalUpdate.VSF_Unit.Start" Send="Create"/><On Terms="SelectionLocalUpdate.VSF_Unit.Stop" Send="Destroy"/>'
ALLIED = ''.join('<Filter index="%s" value="1"/>' % g for g in ('Neutral', 'Enemy'))
PERSIST = 'always visible or lacks a temporary trigger'
HELPER = dict(units=('VSF_Unit',))
REASON = 'the infiltrating player must see the enemy alarm area'


def expect(name, condition, detail=''):
    results.append(bool(condition))
    print(('PASS ' if condition else 'FAIL ') + name + ('' if condition else ': ' + str(detail)))


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    mode = 'wb' if isinstance(data, bytes) else 'w'
    with open(path, mode, **({} if isinstance(data, bytes) else {'encoding': 'utf-8'})) as f:
        f.write(data)


def ring(body='', parent=None, ident='VSF_Ring', events=SELECTED):
    p = ' parent="%s"' % parent if parent else ''
    return '<CActorRange id="%s"%s><Range value="5"/>%s%s</CActorRange>' % (ident, p, events, body)


def helper(**kw):
    if not kw.get('public'):
        kw = dict(HELPER, **kw)
    c = Catalog()
    c.range_ring('VSF_Aura', 5, 'Aura', 'Aura range', **kw)
    return c.files()


def actor(files, ident='VSF_Aura_Ring'):
    for n, b in files.items():
        if n.replace('\\', '/').endswith('ActorData.xml'):
            for e in ET.fromstring(b):
                if e.get('id') == ident:
                    return e
    return None


def bad(rows):
    return [r for r in rows if r[0] in ('FAIL', 'WARN')]


def mutations(c, sub=None, rewrite=None):
    def add(extra, events):
        def run():
            folder = None
            for base, _, _ in os.walk(c):
                if os.path.basename(base).lower() == 'gamedata':
                    folder = base
                    break
            if folder is None:
                folder = os.path.join(c, 'Base.SC2Data', 'GameData')
            path = os.path.join(folder, 'ActorData.xml')
            for name in os.listdir(folder) if os.path.isdir(folder) else []:
                if name.lower() == 'actordata.xml':
                    path = os.path.join(folder, name)
            root = ET.parse(path).getroot() if os.path.exists(path) else ET.Element('Catalog')
            root.append(ET.fromstring(ring(OWN + extra, ident='VSF_MutationRangeRing', events=events)))
            os.makedirs(folder, exist_ok=True)
            with open(path, 'wb') as f:
                f.write(ET.tostring(root, encoding='utf-8'))
        return run

    return {
        'range indicator is always visible': ('range_indicators', add('', LIFE)),
        'range indicator is shown on the minimap': (
            'range_indicators', add('<RangeFlags index="Minimap" value="1"/>', SELECTED)),
    }


def main():
    import checks
    import check_mod as CM

    cases = 0

    def case(name, xml='', expected=(), notes='', extra=None, count=None):
        nonlocal cases
        cases += 1
        files = {'Base.SC2Data\\GameData\\ActorData.xml': ('<Catalog>' + xml + '</Catalog>').encode('utf-8')}
        for n, b in (extra or {}).items():
            key = n if '\\' in n or not n.endswith('.xml') else 'Base.SC2Data\\GameData\\' + n
            files[key] = b if isinstance(b, bytes) else b.encode('utf-8')
        if not isinstance(xml, str):
            raise TypeError(name)
        verify(name, R.check_files(files, notes), expected, count)

    def verify(name, rows, expected=(), count=None):
        found = bad(rows)
        okay = len(found) == len(expected) and all(
            status == 'FAIL' and 'GEN-RANGE-01' in msg and token in msg
            for (status, msg), token in zip(found, expected))
        if not expected:
            okay = okay and any(s == 'PASS' and 'GEN-RANGE-01' in m for s, m in rows)
        if count is not None:
            okay = okay and any(s == 'PASS' and ('%d custom or reused' % count) in m for s, m in rows)
        expect(name, okay, rows)

    visible = 'visible to Ally, Neutral, Enemy'
    mini = 'shown on the minimap'
    public_note = 'RANGE_INDICATOR_PUBLIC: VSF_Aura_Ring :: ' + REASON
    radar_note = 'RANGE_INDICATOR_STOCK: VSF_Aura_Ring | SensorTowerRadar :: equivalent to the public radar every player must know'

    # Helper output
    default = helper()
    e = actor(default)
    expect('default helper is parentless with a prominent white border',
           e is not None and e.get('parent') is None
           and e.find('Range').get('value') == '5'
           and e.find('Icon').get('value') == 'Assets\\Textures\\RadarIcon1.dds'
           and e.find('IconArcLength').get('value') == '1.5'
           and e.find('IconTint').get('value') == '255,255,255,255', None if e is None else ET.tostring(e))
    expect('default helper creates on selection and destroys on deselection',
           [(x.get('Terms'), x.get('Send')) for x in e.findall('On')] ==
           [('SelectionLocalUpdate.VSF_Unit.Start', 'Create'), ('SelectionLocalUpdate.VSF_Unit.Stop', 'Destroy'),
            ('Behavior.VSF_Aura.Off', 'Destroy')])
    expect('default helper hides the ring from allies, neutrals and enemies and from the minimap',
           {x.get('index'): x.get('value') for x in e.findall('Filter')} == {'Ally': '1', 'Neutral': '1', 'Enemy': '1'}
           and e.find('RangeFlags').get('value') == '0')
    verify('default helper passes', R.check_files(default), count=1)
    multi = actor(helper(units=('VSF_Unit', 'VSF_OtherUnit')))
    expect('helper covers every listed structure',
           {x.get('Terms') for x in multi.findall('On') if x.get('Send') == 'Create'} ==
           {'SelectionLocalUpdate.VSF_Unit.Start', 'SelectionLocalUpdate.VSF_OtherUnit.Start'})
    for name, units in (('helper without units is rejected', ()), ('helper with an invalid unit is rejected', ('bad"id',))):
        try:
            Catalog().range_ring('VSF_Aura', 5, 'Aura', 'Aura range', units=units)
            err = None
        except ValueError as ex:
            err = str(ex)
        expect(name, bool(err), err)
    pub = helper(public=True)
    expect('public helper shows the world ring but not the minimap ring',
           actor(pub).findall('Filter') == [] and actor(pub).find('RangeFlags').get('value') == '0')
    verify('public helper without documentation fails', R.check_files(pub), [PERSIST, visible])
    verify('public helper with documented alarm passes', R.check_files(pub, public_note), count=1)
    radar = helper(public=True, minimap=True)
    expect('explicit radar helper enables the minimap', actor(radar).find('RangeFlags').get('value') == '1')
    verify('explicit radar without documentation fails three times', R.check_files(radar), [PERSIST, visible, mini])
    verify('public alarm exception does not allow the minimap', R.check_files(radar, public_note), [mini])
    verify('documented public radar passes', R.check_files(radar, radar_note), count=1)
    for name, kw in (('minimap without public is rejected', {'minimap': True}),
                     ('non-boolean public flag is rejected', {'public': 'yes'})):
        try:
            helper(**kw)
            err = None
        except ValueError as ex:
            err = str(ex)
        expect(name, bool(err), err)

    # Data variants
    case('owner-only selection ring passes', ring(OWN), count=1)
    case('owner-only persistent ring fails', ring(OWN, events=LIFE), [PERSIST])
    case('unfiltered persistent ring fails', ring(events=LIFE), [PERSIST, visible])
    case('unfiltered selection ring fails', ring(), [visible])
    for missing in ('Ally', 'Neutral', 'Enemy'):
        f = ''.join('<Filter index="%s" value="1"/>' % g for g in ('Ally', 'Neutral', 'Enemy') if g != missing)
        case('ring visible only additionally to %s fails' % missing, ring(f), ['visible to %s;' % missing])
    case('ring derived from Sensor Tower inherits all defects', ring(parent='SensorTowerRadar'), [PERSIST, visible, mini])
    case('filtered ring derived from Sensor Tower still inherits persistent and minimap defects',
         ring(OWN, parent='SensorTowerRadar'), [PERSIST, mini])
    case('child inherits owner-only filters', ring(OWN) + ring(parent='VSF_Ring', ident='VSF_Child'), count=2)
    case('child can override an inherited filter',
         ring(OWN) + ring('<Filter index="Ally" value="0"/>', parent='VSF_Ring', ident='VSF_Child'),
         ['VSF_Child: visible to Ally;'])
    case('owner-only ring on the minimap fails', ring(OWN + '<RangeFlags index="Minimap" value="1"/>'), [mini])
    case('owner-only ring with a minimap icon fails', ring(OWN + '<MinimapIcon value="Assets\\Textures\\icon.dds"/>'), [mini])
    case('owner-only ring with minimap disabled passes', ring(OWN + '<RangeFlags index="Minimap" value="0"/>'), count=1)
    def ghost(host='VSF_Ghost', parent='PlacementModel', start=True, end=True):
        return ('<CActorModel id="%s" parent="%s">' % (host, parent)
                + ('<On Terms="ActorCreation" Send="Create VSF_Ring"/>' if start else '')
                + ('<On Terms="ActorDestruction" Target="VSF_Ring" Send="Destroy"/>' if end else '')
                + '</CActorModel>')

    case('placement ring without filters fails', ring(events='') + ghost(), ['visible to Neutral, Enemy;'])
    case('filtered placement ring passes', ring(OWN, events='') + ghost(), count=1)
    for enemy in ('Neutral', 'Enemy'):
        f = ''.join('<Filter index="%s" value="1"/>' % g for g in ('Neutral', 'Enemy') if g != enemy)
        case('placement ring visible to %s fails' % enemy, ring(f, events='') + ghost(), ['visible to %s;' % enemy])
    case('placement ring visible to allies while placing passes', ring(ALLIED, events='') + ghost(), count=1)
    case('selection ring visible to allies fails', ring(ALLIED), ['visible to Ally;'])
    case('placement and selection ring visible to allies fails', ring(ALLIED) + ghost(), ['visible to Ally;'])
    case('placement ring remaining after placement fails',
         ring(OWN, events='') + ghost(end=False), ['not removed after end of placement on VSF_Ghost'])
    case('selection ring remaining after deselection fails',
         ring(OWN, events='<On Terms="SelectionLocalUpdate.VSF_Unit.Start" Send="Create"/>'),
         ['not removed after end of SelectionLocalUpdate.VSF_Unit.Start'])
    case('selection ring removed only for another unit fails',
         ring(OWN, events='<On Terms="SelectionLocalUpdate.VSF_Unit.Start" Send="Create"/>'
              '<On Terms="SelectionLocalUpdate.VSF_OtherUnit.Stop" Send="Destroy"/>'),
         ['not removed after end of SelectionLocalUpdate.VSF_Unit.Start'])
    case('selection ring also created on unit birth fails',
         ring(OWN, events=SELECTED + '<On Terms="UnitBirth.VSF_Unit" Send="Create"/>'), [PERSIST])
    case('ring without any creation event fails', ring(OWN, events=''), [PERSIST])
    for host in ('CreepTumorPlacementModel', 'VSF_CreepTumorCursor'):
        if host == 'CreepTumorPlacementModel':
            xml = '<CActorModel id="CreepTumorPlacementModel"><On Terms="ActorCreation" Send="Create VSF_Ring"/><On Terms="ActorDestruction" Target="VSF_Ring" Send="Destroy"/></CActorModel>'
        else:
            xml = ghost(host)
        case('creep tumor placement fails: ' + host, ring(OWN, events='') + xml,
             ['shown for creep tumor placement or a post-placement placeholder'])
    case('explicitly assigned tumor cursor fails even with another name',
         ring(OWN, events='') + ghost('VSF_OtherCursor')
         + '<CActorUnit id="CreepTumor"><PlacementActorModel value="VSF_OtherCursor"/></CActorUnit>',
         ['shown for creep tumor placement or a post-placement placeholder'])
    case('ring on a post-placement placeholder fails',
         ring(OWN, events='') + ghost('VSF_LaterCursor', 'PlaceholderModel'),
         ['shown for creep tumor placement or a post-placement placeholder'])
    cleanup = ('<On Terms="ActorDestruction" Target="VSF_Ring" Send="Destroy"/>')
    case('inherited cursor signals removed from creep tumors and placeholders pass',
         ring(ALLIED, events='')
         + '<CActorModel id="PlacementModel"><On Terms="ActorCreation" Send="Create VSF_Ring"/>' + cleanup + '</CActorModel>'
         + ''.join('<CActorModel id="%s"><Remove Terms="ActorCreation" Send="Create VSF_Ring"/></CActorModel>' % h
                   for h in sorted(set(['PlaceholderModel', 'PlaceholderModelStaticPosition', 'OracleStasisTrapPlaceholder',
                                        'CreepTumorPlacementModel', 'ZergPlacementModelCreepTumor',
                                        'PointDefenseDronePlaceholderModel']))), count=1)
    case('inherited cursor signals left on creep tumors and placeholders fail',
         ring(ALLIED, events='')
         + '<CActorModel id="PlacementModel"><On Terms="ActorCreation" Send="Create VSF_Ring"/>' + cleanup + '</CActorModel>',
         ['shown for creep tumor placement or a post-placement placeholder'])

    def broadcast(host='PylonPlacementModel', end=True):
        on = '<On Terms="ActorCreation" Target="::external.VSF_List" Send="Signal VSF_Show"/>'
        off = '<On Terms="ActorDestruction" Target="::external.VSF_List" Send="Signal VSF_Hide"/>'
        return (ring(ALLIED, events='')
                + '<CActorList id="VSF_List"><On Terms="GameInitialize" Send="Create"/>'
                  '<On Terms="Signal.*.VSF_Show" Target="::Contents" Send="Create VSF_Ring"/>'
                + ('<On Terms="Signal.*.VSF_Hide" Target="VSF_Ring" Send="Destroy"/>' if end else '')
                + '</CActorList><CActorModel id="%s">%s%s</CActorModel>' % (host, on, off))

    case('existing structures show rings through the local placement cursor', broadcast(), count=1)
    case('broadcast placement rings remaining after placement fail', broadcast(end=False),
         ['not removed after end of placement on PylonPlacementModel'])
    case('broadcast rings from an ordinary actor fail',
         broadcast().replace('PylonPlacementModel', 'VSF_Ordinary'), [PERSIST, 'visible to Ally;'])

    replica = ('<CActorModel id="VSF_CrawlerCopy" parent="SpineCrawlerPlacementModel"/>'
               '<CActorUnit id="SpineCrawler"><PlaceholderActorModel value="VSF_CrawlerCopy"/></CActorUnit>')
    case('copy replacing the same stock crawler placeholder keeps its unchanged stock indicator', replica, count=0)
    case('copy replacing the same stock crawler placement cursor keeps its unchanged stock indicator',
         replica.replace('PlaceholderActorModel', 'PlacementActorModel'), count=0)
    stock_problem = 'SpineCrawlerProtectRange (used by VSF_CrawlerCopy): always visible'

    def reuse(name, xml, extra=None):
        files = {'Base.SC2Data\\GameData\\ActorData.xml': ('<Catalog>' + xml + '</Catalog>').encode()}
        for n, b in (extra or {}).items():
            files[n] = b.encode()
        rows = R.check_files(files)
        found = bad(rows)
        expect(name, bool(found) and all(st == 'FAIL' for st, _ in found)
               and any('SpineCrawlerProtectRange' in m and 'always visible' in m for _, m in found), rows)

    reuse('copy of a stock placement cursor used by another stock building fails',
          replica.replace('id="SpineCrawler"><', 'id="Bunker"><'))
    reuse('copy of a stock placement cursor used by a custom building fails',
          replica.replace('<CActorUnit id="SpineCrawler">', '<CActorUnit id="VSF_Building" parent="SpineCrawler">'))
    reuse('copy used by an additional custom building fails',
          replica + '<CActorUnit id="VSF_Building"><PlacementActorModel value="VSF_CrawlerCopy"/></CActorUnit>')
    reuse('copy spawned by another actor fails',
          replica + '<CActorModel id="VSF_Spawner"><On Terms="ActorCreation" Send="Create VSF_CrawlerCopy"/></CActorModel>')
    reuse('copy created by a script fails', replica,
          {'MapScript.galaxy': 'void Test () { ActorCreate(PlayerGroupAll(), "VSF_CrawlerCopy", "", "", ""); }'})
    reuse('unused copy of a stock placement cursor fails',
          '<CActorModel id="VSF_CrawlerCopy" parent="SpineCrawlerPlacementModel"/>')
    reuse('copy that adds another creation of the stock indicator fails',
          replica.replace('<CActorModel id="VSF_CrawlerCopy" parent="SpineCrawlerPlacementModel"/>',
                          '<CActorModel id="VSF_CrawlerCopy" parent="SpineCrawlerPlacementModel"><On Terms="ActorCreation" Send="Create SpineCrawlerProtectRange"/></CActorModel>'))
    reuse('copy fails when the inherited stock indicator is modified',
          replica + '<CActorRange id="SpineCrawlerProtectRange"><RangeFlags index="Minimap" value="1"/></CActorRange>')
    reuse('copy inherited by a different descendant building fails',
          replica + '<CActorUnit id="VSF_Child"><PlaceholderActorModel value="VSF_CrawlerCopy"/></CActorUnit>')
    case('placement of a normal building does not trigger a look-alike tumor failure',
         ring(OWN, events='') + ghost('VSF_TumorFungusCursor'), count=1)

    case('range splat without filters fails', '<CActorSplat id="VSF_AuraRangeSplat">' + SELECTED + '</CActorSplat>', [visible])
    case('persistent range splat fails', '<CActorSplat id="VSF_AuraRangeSplat">' + LIFE + OWN + '</CActorSplat>', [PERSIST])
    case('filtered range model passes', '<CActorModel id="VSF_AuraRadius">' + SELECTED + OWN + '</CActorModel>', count=1)
    case('custom actor whose model asset depicts a radius is detected',
         '<CActorSplat id="VSF_Decal"><Model value="VSF_DecalModel"/>' + SELECTED + '</CActorSplat>', [visible],
         extra={'ModelData.xml': '<Catalog><CModel id="VSF_DecalModel"><Model value="Assets\\Effects\\AuraRadius.m3"/></CModel></Catalog>'})
    case('ordinary decorative model is not a range indicator',
         '<CActorModel id="VSF_Decoration"><On Terms="ActorCreation" Send="Create"/></CActorModel>', count=0)

    local = '<On Terms="SelectionLocalUpdate.VSF_Unit.Start" Send="Create"/><On Terms="SelectionLocalUpdate.VSF_Unit.Stop" Send="Destroy"/>'
    case('selection-only indicator passes', ring(OWN, events=local), count=1)
    case('targeting indicator passes', ring(OWN, parent='RangeAbil', events=''), count=1)
    case('selection-only indicator on the minimap fails',
         ring(OWN + '<RangeFlags index="Minimap" value="1"/>', events=local), [mini])
    case('local indicator also created persistently fails', ring(events=local + LIFE), [PERSIST, visible])
    case('script creation removes the local-only exemption', ring(OWN, events=local), [PERSIST],
         extra={'MapScript.galaxy': 'void Test () { ActorCreate(PlayerGroupAll(), "VSF_Ring", "Unit", null, ""); }'})
    case('commented script creation is ignored', ring(OWN, events=local), count=1,
         extra={'MapScript.galaxy': '// ActorCreate(PlayerGroupAll(), "VSF_Ring", "", null, "");\n/* ActorCreate(x, "VSF_Ring"); */'})
    case('indexed event change is preserved from stock data',
         ring(OWN, parent='ShieldBatteryRange', events='', ), count=1)

    # Reuse and modification of stock indicators
    case('unchanged stock indicators are not reported', '', count=0)
    case('changing only the appearance of a stock ring is not reported',
         '<CActorRange id="SensorTowerRadar"><Range value="10"/></CActorRange>', count=0)
    case('overriding a stock owner-only ring to show allies fails',
         '<CActorRange id="BatteryOverchargeRange"><Filter index="Ally" value="0"/><RangeFlags index="Minimap" value="0"/></CActorRange>',
         [PERSIST, 'visible to Ally;'])
    rows = R.check_files({'Base.SC2Data\\GameData\\ActorData.xml':
        ('<Catalog><CActorRange default="1"><RangeFlags index="Minimap" value="1"/></CActorRange>' + ring(OWN) + '</Catalog>').encode()})
    found = bad(rows)
    expect('changing default range visibility is detected for custom and stock rings',
           len([r for r in found if ' VSF_Ring: shown on the minimap' in r[1]]) == 1
           and len([r for r in found if ' CreepTumorSpreadRange: shown on the minimap' in r[1]]) == 1
           and len([r for r in found if ' BatteryOverchargeRange: shown on the minimap' in r[1]]) == 1
           and all(s == 'FAIL' for s, m in found)
           and {m.split(' ')[1].rstrip(':') for _, m in found if 'shown on the minimap' in m}
           == {'VSF_Ring'} | {k for k in R.stock()['indicators'] if R.stock()['actors'][k]['tag'] == 'CActorRange'},
           [r[1].split(';')[0] for r in found])
    case('clone of a Sensor Tower reuses its public ring',
         extra={'UnitData.xml': '<Catalog><CUnit id="VSF_Tower" parent="SensorTower"/></Catalog>'},
         expected=[PERSIST, visible, mini])
    case('unit removing the stock radar passes',
         extra={'UnitData.xml': '<Catalog><CUnit id="VSF_Tower" parent="SensorTower"><BehaviorArray index="0" removed="1"/></CUnit></Catalog>'},
         count=0)
    case('script applying the stock radar behavior fails',
         extra={'MapScript.galaxy': 'void Test () { UnitAddBehavior(u, "SensorTowerRadar", c_playerAny); }'},
         expected=[PERSIST, visible, mini])
    case('custom host creating a stock public ring fails',
         '<CActorModel id="VSF_Host"><On Terms="ActorCreation" Send="Create SensorTowerRadar"/></CActorModel>',
         [PERSIST, visible, mini])
    case('custom host inheriting creation of a stock public ring fails',
         '<CActorModel id="VSF_Host" parent="VSF_Base"/>'
         + '<CActorModel id="VSF_Base"><On Terms="ActorCreation" Send="Create SensorTowerRadar"/></CActorModel>',
         [PERSIST, visible, mini])
    case('dynamic filter change fails',
         ring(OWN + '<On Terms="ActorCreation" Send="SetFilter Ally 0"/>'), ['actor events change its player filters'])
    case('unknown parent fails', ring(OWN, parent='VSF_Missing'), ['parent VSF_Missing is unknown'])
    case('malformed catalog fails', extra={'ActorData.xml': '<Catalog>'}, expected=['cannot read catalog'])

    # Exceptions
    case('equivalent stock power field with documentation passes',
         '<CActorSplat id="VSF_Ring" parent="PowerVisual">' + SELECTED + '</CActorSplat>', count=1,
         notes='RANGE_INDICATOR_STOCK: VSF_Ring | PowerVisual :: shared base power field like the stock Pylon')
    case('persistent custom copy of a stock power field fails despite a stock reference',
         '<CActorSplat id="VSF_Ring" parent="PowerVisual">' + LIFE + '</CActorSplat>',
         [PERSIST],
         notes='RANGE_INDICATOR_STOCK: VSF_Ring | PowerVisual :: shared base power field like the stock Pylon')
    case('stock reference to an owner-only indicator does not allow public display',
         ring(), [visible, 'does not permit this display'],
         notes='RANGE_INDICATOR_STOCK: VSF_Ring | CreepTumorRangeSplat :: claimed equivalent to the creep tumor cursor')
    case('owner-only stock minimap display does not allow a custom minimap ring',
         ring(OWN + '<RangeFlags index="Minimap" value="1"/>'), [mini, 'does not permit this display'],
         notes='RANGE_INDICATOR_STOCK: VSF_Ring | BatteryOverchargeRange :: claimed equivalent to an ability indicator')
    case('unknown stock reference fails', ring(), [visible, 'is not a stock range indicator'],
         notes='RANGE_INDICATOR_STOCK: VSF_Ring | NoSuchIndicator :: this stock indicator does not exist')
    case('exception without a concrete reason fails', ring(), ['invalid or duplicate exception', visible],
         notes='RANGE_INDICATOR_PUBLIC: VSF_Ring :: ok')
    case('exception for another actor does not apply',
         ring(OWN, ident='VSF_Other') + ring(), [visible],
         notes='RANGE_INDICATOR_PUBLIC: VSF_Other :: ' + REASON)
    case('exception naming a nonexistent actor fails', ring(OWN), ['which is not a range indicator in this build'],
         notes='RANGE_INDICATOR_PUBLIC: VSF_Typo :: ' + REASON)
    case('conflicting duplicate exceptions fail', ring(), ['invalid or duplicate exception'],
         notes='- RANGE_INDICATOR_PUBLIC: VSF_Ring :: ' + REASON + '\n- RANGE_INDICATOR_PUBLIC: VSF_Ring :: another reason for showing this ring')
    case('unfilled design template lines are ignored', ring(OWN), count=1, notes='\n'.join(R.TEMPLATE_LINES))
    with mock.patch.object(R, 'stock', side_effect=RuntimeError('broken data')):
        verify('checker crash is a failure', R.check_files({}), ['could not run'])

    d = R.stock()
    base = R.Resolver(d['actors'], d['units'], d['models'])
    ev = [x.get('Terms') for x in base.resolve('DisruptorPurificationNovaTargettedRange')['events'] if x.get('Send') == 'Create']
    expect('stock snapshot keeps later indexed event overrides',
           ev == ['UnitBirth.Disruptor', 'AbilCooldown.PurificationNovaTargeted.Regen'], ev)
    ev = [x.get('Terms') for x in base.resolve('CreepTumorSpreadRange')['events'] if x.get('Send') == 'Create']
    expect('stock snapshot keeps removed events removed', ev == ['ActorCreation.CreepTumorPlacementModel'], ev)

    # End-to-end: generated map archives and mod folders through the registered checks.
    with tempfile.TemporaryDirectory(prefix='range_indicators_') as tmp:
        build = os.path.join(tmp, 'build')
        os.makedirs(build)
        runpy.run_path(os.path.join(ROOT, 'tests', 'fixtures', 'good_mission.py'))['make']().build(
            os.path.join(build, 'Fixture.SC2Map'))
        original = reader.read_folder(os.path.join(build, 'Fixture_components'))

        def norm(n):
            return n.replace('/', '\\').lower()

        def make(label, cat, note=None, embedded=False):
            folder = os.path.join(tmp, label)
            os.makedirs(folder, exist_ok=True)
            files = {n: b for n, b in original.items()
                     if norm(n) not in ('base.sc2data\\gamedata\\actordata.xml', 'base.sc2data\\gamedata\\behaviordata.xml')}
            for n, b in original.items():
                for cn, cb in cat.items():
                    if norm(n) == norm(cn):
                        root = ET.fromstring(b)
                        for child in ET.fromstring(cb):
                            root.append(child)
                        files[n] = ET.tostring(root, encoding='utf-8')
                        break
            for cn, cb in cat.items():
                if not any(norm(n) == norm(cn) for n in files):
                    files[cn] = cb
            if note and embedded:
                files['Design_Note.md'] = note.encode('utf-8')
            elif note:
                write(os.path.join(folder, 'Design_Note.md'), note)
            archive = os.path.join(folder, 'Fixture.SC2Map')
            mpq.write(archive, files)
            mod = os.path.join(folder, 'Fixture.SC2Mod')
            for n, b in cat.items():
                write(os.path.join(mod, *n.replace('/', '\\').split('\\')), b)
            return archive, mod

        good, good_mod = make('good', default)
        old = {'Base.SC2Data\\GameData\\ActorData.xml':
               ('<Catalog>' + ring('<RangeFlags index="Minimap" value="1"/>', parent='SensorTowerRadar', ident='VSF_Aura_Ring') + '</Catalog>').encode()}
        badmap, badmod = make('bad', old)
        documented, docmod = make('documented', pub, public_note)
        embedded, _ = make('embedded', pub, public_note, embedded=True)
        unrelated, _ = make('unrelated', pub)
        write(os.path.join(tmp, 'unrelated', 'Other_Notes.md'), public_note)

        for label, archive, mod, expected in (
                ('good', good, good_mod, []),
                ('bad', badmap, badmod, [PERSIST, visible, mini]),
                ('documented', documented, docmod, []),
                ('embedded', embedded, None, []),
                ('unrelated note', unrelated, None, [PERSIST, visible])):
            ctx = checks.Ctx(archive)
            entry = checks.REGISTRY.get('range_indicators')
            expect('map check is registered for ' + label,
                   bool(entry) and entry.get('rules') == ['GEN-RANGE-01'] and 'ladder' in entry.get('kinds', ()), entry)
            verify('registered map check: ' + label + ' generated map', entry['fn'](ctx), expected)
            if label in ('good', 'bad'):
                out = os.path.join(tmp, label + '.json')
                subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'checks', 'run_all.py'), archive,
                                '--map-only', '--json', out], capture_output=True, text=True)
                with open(out, encoding='utf-8') as f:
                    report = [(r['status'], r['msg']) for r in json.load(f) if r['check'] == 'range_indicators']
                verify('run_all.py: ' + label + ' generated map', report, expected)
            if mod:
                report = [r for r in CM.run(mod) if 'GEN-RANGE-01' in r[1]]
                verify('check_mod.py: ' + label + ' mod', report, expected)

    print('range indicator selftest: %d/%d passed' % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main())
