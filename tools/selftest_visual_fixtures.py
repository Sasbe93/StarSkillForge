"""Known-bad map fixtures for morph cleanup and merged model checks."""
import json, os, sys
HERE=os.path.dirname(os.path.abspath(__file__))

def mutations(c, sub, rewrite):
    def writer(files):
        def inject():
            for name, data in files.items():
                p=os.path.join(c, *name.replace(chr(92),'/').split('/'))
                os.makedirs(os.path.dirname(p),exist_ok=True)
                with open(p,'wb') as f:
                    f.write(data)
        return inject

    actor=b'<Catalog><CActorUnit id="FixtureFadeBase" unitName="FixtureFadeBase"><On Terms="AbilMorph.*.Start; MorphFrom FixtureFadeBase" Send="SetOpacity 0"/></CActorUnit></Catalog>'
    attachments=b'<Catalog><CActorModel id="FixtureMorphPart" parent="ModelAddition"/></Catalog>'
    morph={
      'Base.SC2Data/GameData/UnitData.xml':b'<Catalog><CUnit id="FixtureMorphBase"><AbilArray Link="FixtureMorph"/></CUnit></Catalog>',
      'Base.SC2Data/GameData/AbilData.xml':b'<Catalog><CAbilMorph id="FixtureMorph"><InfoArray index="0" Unit="FixtureMorphNext"/></CAbilMorph></Catalog>',
      'Base.SC2Data/GameData/ActorData.xml':b'<Catalog><CActorUnit id="FixtureMorphBase" unitName="FixtureMorphBase"><On Terms="ActorCreation" Send="Create FixtureMorphPart"/></CActorUnit><CActorUnit id="FixtureMorphNext" unitName="FixtureMorphNext"><On Terms="AbilMorph.*.Finish; MorphFrom FixtureMorphBase; MorphTo FixtureMorphNext" Send="Create"/></CActorUnit><CActorModel id="FixtureMorphPart" parent="ModelAddition"/></Catalog>'
    }
    sys.path.insert(0,HERE)
    import selftest_visual_preservation as S
    source=S.make_m3(['Bone%02d'%i for i in range(10)],{'Stand':8})
    small=S.make_m3(['Bone00'],{'Stand':1})
    import checks_visual_preservation as V
    merged={
      'StarSkillForge/merged_models.json':json.dumps([{'merged':'Assets/FixtureMerged.m3','source':V.m3_info(source)}]).encode(),
      'Assets/FixtureMerged.m3':small
    }
    return {
      'Morph: actor faded at start is never restored':('morph_actor_cleanup',writer({'Base.SC2Data/GameData/ActorData.xml':actor})),
      'Morph: old actor and attachment survive morph finish':('morph_attachment_cleanup',writer(morph)),
      'Merged model: source skeleton and animation reduced':('merged_model_skeleton',writer(merged)),
    }
