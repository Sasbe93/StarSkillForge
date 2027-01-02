"""Known-bad saved-map mutations for opening, asset, mission, terrain and ability-gate checks."""
import json
import os
import re
import struct
import xml.etree.ElementTree as ET


def mutations(c, sub, rewrite):
    def path(*p):
        return os.path.join(c, *p)

    def write(p, data):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'wb') as f:
            f.write(data if isinstance(data, bytes) else data.encode('utf-8'))

    def read(p):
        with open(p, encoding='utf-8') as f:
            return f.read()

    def manifest(fn):
        p = path('StarSkillForge', 'manifest.json')
        d = json.loads(read(p))
        fn(d)
        write(p, json.dumps(d))

    def objects(xml):
        rewrite(path('Objects'), lambda t: t.replace('</PlacedObjects>', xml + '</PlacedObjects>'))

    def unit(i, typ, x, y, player=1):
        return '<ObjectUnit Id="%d" Position="%g,%g,0" UnitType="%s" Player="%d"/>' % (i, x, y, typ, player)

    def script(body):
        rewrite(path('MapScript.galaxy'), lambda t: t + '\n' + body + '\n')

    def brief(text):
        p = os.path.join(os.path.dirname(c), 'Design_Brief.md')
        # Start from the good fixture's brief so only the mutated declaration is wrong.
        src = os.path.join(os.path.dirname(os.path.dirname(c)), 'good', 'Design_Brief.md')
        old = read(src) if os.path.isfile(src) else ''
        keys = {l.split(':', 1)[0] for l in text.splitlines() if ':' in l}
        kept = [l for l in old.splitlines() if l.split(':', 1)[0] not in keys]
        write(p, '\n'.join(kept + text.splitlines()) + '\n')

    def enemy():
        p = path('Objects')
        tree = ET.parse(p)
        root = tree.getroot()
        for e in list(root):
            if e.tag == 'ObjectUnit' and e.get('Player') == '2' and e.get('UnitType') in (
                    'Marine', 'Marauder', 'Hellion', 'SCV'):
                root.remove(e)
        tree.write(p, encoding='utf-8', xml_declaration=True)

    def imported():
        root = path('Base.SC2Data', 'GameData')
        write(os.path.join(root, 'MutationImport.xml'),
              '<Catalog><CUnit id="VSF_ImportedFixture" parent="Marine"/>'
              '<CActorUnit id="VSF_ImportedFixture" unitName="VSF_ImportedFixture"><Model value="VSF_ImportedFixtureModel"/></CActorUnit>'
              '<CModel id="VSF_ImportedFixtureModel"><Model value="Assets\\Units\\VSF_ImportedFixture.m3"/></CModel></Catalog>')

    def minimap():
        from sc2forge import mapinfo
        mi = path('MapInfo')
        with open(mi, 'rb') as f:
            d = mapinfo.parse(f.read())
        d['width'] = 160
        d['height'] = 160
        write(mi, mapinfo.write(d))
        os.remove(path('Minimap.tga'))

    def no_pathing():
        d = json.loads(read(path('StarSkillForge', 'manifest.json')))
        w, h = d['size']
        write(path('CellAttribute_Pnp'), struct.pack('<I', w * h * 8) + bytes([255]) * (w * h))

    gate = 'ABILITY_GATE: Sunken Arch :: 38,38,43,43 :: Blink :: protected :: sealed by a ruin that opens when the hero blinks'

    def gate_blocker():
        brief(gate)
        objects(unit(990010, 'DestructibleRock4x4', 40, 40, 0))

    def gate_objective():
        brief(gate)
        script('void vsf_MutationObjective () {\n'
               'ObjectiveCreate(StringToText("Open the Sunken Arch"), StringToText("Blink across."), c_objectiveStateActive, true);\n}')

    fx = ('<Catalog>'
          '<CActorModel id="VSF_FixtureFirstImpact"><Model value="VSF_SameImpact"/><On Terms="Effect.VSF_FixtureFirst.Start" Send="Create"/></CActorModel>'
          '<CActorModel id="VSF_FixtureSecondImpact"><Model value="VSF_SameImpact"/><On Terms="Effect.VSF_FixtureSecond.Start" Send="Create"/></CActorModel>'
          '</Catalog>')

    def protection():
        brief('OBJECTIVE_PROTECTION: the ancient relay remains protected until the player reaches it')
        manifest(lambda d: d.update(unit_setup=[]))

    return {
        'story mission without chapter loading text': ('story_opening', lambda: manifest(lambda d: d.update(loading_screen={'source': 'minimap'}))),
        'victory from an unarmed empty target count': ('objective_guard', lambda: script(
            'bool vsf_MutationVictory (bool testConds, bool runActions) {\n'
            'if (UnitGroupCount(UnitGroupEmpty(), c_unitCountAlive) == 0) {\n'
            'GameOver(1, c_gameOverVictory, true, true);\n}\nreturn true;\n}')),
        'enemy base loses its defenders and workers': ('enemy_bases_preplaced', enemy),
        'starting Gateway outside every pylon field': ('powered_start', lambda: objects(
            unit(990001, 'Pylon', 12, 12, 1) + unit(990002, 'Gateway', 40, 40, 1))),
        'every doodad repeats one prop': ('place_readability', lambda: rewrite(
            path('Objects'), lambda t: re.sub(r'(<ObjectDoodad\b[^>]*\bType=")[^"]+', r'\g<1>AgriaTree', t))),
        'custom unit uses a missing imported model': ('custom_model_tav', imported),
        'two custom abilities share one impact effect': ('custom_fx_unique', lambda: write(
            path('Base.SC2Data', 'GameData', 'ActorData.xml'), fx)),
        'campaign script reveals the entire map': ('campaign_fog', lambda: script(
            'void vsf_MutationReveal () {\nVisRevealArea(1, RegionEntireMap(), true);\n}')),
        'player Marine lacks Stimpack research': ('tech_availability', lambda: objects(unit(990003, 'Marine', 40, 40, 1))),
        'brief duration differs from map size': ('mission_duration', lambda: brief('MAP_SIZE: 64x64')),
        'declared protected objective has no protection': ('objective_protection', protection),
        'large campaign map ships without a minimap': ('minimap_readability', minimap),
        'invisible no-pathing covers flat ground': ('visual_impassable', no_pathing),
        'declared chamber has no composed scenery': ('composed_chambers', lambda: brief(
            'CHAMBER: Hollow Landing :: 0,0,1,1 :: ruin and vegetation around the entrance')),
        'ability gate sealed by a destructible rock': ('gate_blockers', gate_blocker),
        'ability gate is the main objective': ('ability_objectives', gate_objective),
    }
