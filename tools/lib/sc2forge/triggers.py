"""Editor-visible logic: Triggers XML (custom script element + 'Map Initialization' trigger with a Custom Script
action) and the matching MapScript.galaxy in the layout the editor generates. After an editor save the editor
regenerates MapScript.galaxy from the Triggers file, so all logic lives in the Triggers file."""
import random
from xml.sax.saxutils import escape

def _id(rng): return '%08X' % rng.getrandbits(32)

def build(custom_code, map_name, seed=7, init_call='vsf_MissionInit();'):
    rng = random.Random(seed)
    cs, tr, ev, ac = _id(rng), _id(rng), _id(rng), _id(rng)
    code = '\n'.join('            ' + l if l.strip() else '' for l in escape(custom_code).split('\n'))
    xml = ('<?xml version="1.0" encoding="utf-8"?>\n<TriggerData>\n    <Root>\n'
           '        <Item Type="CustomScript" Id="%s"/>\n        <Item Type="Trigger" Id="%s"/>\n    </Root>\n'
           '    <Element Type="CustomScript" Id="%s">\n        <ScriptCode>\n%s\n        </ScriptCode>\n    </Element>\n'
           '    <Element Type="Trigger" Id="%s">\n        <Event Type="FunctionCall" Id="%s"/>\n        <Action Type="FunctionCall" Id="%s"/>\n    </Element>\n'
           '    <Element Type="FunctionCall" Id="%s">\n        <FunctionDef Type="FunctionDef" Library="Ntve" Id="00000120"/>\n    </Element>\n'
           '    <Element Type="FunctionCall" Id="%s">\n        <FunctionDef Type="FunctionDef" Library="Ntve" Id="00000123"/>\n'
           '        <ScriptCode>\n            %s\n        </ScriptCode>\n    </Element>\n</TriggerData>\n') % (
        cs, tr, cs, code, tr, ev, ac, ev, ac, escape(init_call))
    strings = {'CustomScript/Name/%s' % cs: 'StarSkillForge Runtime', 'Trigger/Name/%s' % tr: 'Map Initialization'}
    script = ('//' + '=' * 98 + '\n// \n// Generated Map Script\n// \n// Name:   %s\n// \n//' + '=' * 98 + '\n'
              'include "TriggerLibs/NativeLib"\n\n'
              '//' + '-' * 98 + '\n// Library Initialization\n//' + '-' * 98 + '\nvoid InitLibs () {\n    libNtve_InitLib();\n}\n\n'
              '//' + '-' * 98 + '\n// Custom Script: StarSkillForge Runtime\n//' + '-' * 98 + '\n%s\n\n'
              'void InitCustomScript () {\n}\n\n'
              '//' + '-' * 98 + '\n// Trigger: Map Initialization\n//' + '-' * 98 + '\ntrigger gt_MapInitialization;\n\n'
              'bool gt_MapInitialization_Func (bool testConds, bool runActions) {\n    // Actions\n    if (!runActions) {\n        return true;\n    }\n\n'
              '    %s\n    return true;\n}\n\n'
              'void gt_MapInitialization_Init () {\n    gt_MapInitialization = TriggerCreate("gt_MapInitialization_Func");\n'
              '    TriggerAddEventMapInit(gt_MapInitialization);\n}\n\n'
              '//' + '-' * 98 + '\n// Trigger Initialization\n//' + '-' * 98 + '\nvoid InitTriggers () {\n    gt_MapInitialization_Init();\n}\n\n'
              '//' + '-' * 98 + '\n// Map Initialization\n//' + '-' * 98 + '\nvoid InitMap () {\n    InitLibs();\n    InitCustomScript();\n    InitTriggers();\n}\n') % (
        map_name, custom_code, init_call)
    return xml.encode('utf-8'), script.encode('utf-8'), strings

def build_melee(map_name, seed=7):
    """Standard melee trigger exactly as on Blizzard ladder maps: Map Initialization with MeleeInitResources,
    MeleeInitUnits, MeleeInitAI, MeleeInitOptions (Ntve 143, 145, 150, 148)."""
    rng = random.Random(seed); tr, ev = _id(rng), _id(rng); acts = [(_id(rng), n) for n in ('00000143', '00000145', '00000150', '00000148')]
    xml = ('<?xml version="1.0" encoding="utf-8"?>\n<TriggerData>\n    <Root>\n        <Item Type="Trigger" Id="%s"/>\n    </Root>\n'
           '    <Element Type="Trigger" Id="%s">\n        <Event Type="FunctionCall" Id="%s"/>\n' % (tr, tr, ev)
           + ''.join('        <Action Type="FunctionCall" Id="%s"/>\n' % a for a, _ in acts) + '    </Element>\n'
           '    <Element Type="FunctionCall" Id="%s">\n        <FunctionDef Type="FunctionDef" Library="Ntve" Id="00000120"/>\n    </Element>\n' % ev
           + ''.join('    <Element Type="FunctionCall" Id="%s">\n        <FunctionDef Type="FunctionDef" Library="Ntve" Id="%s"/>\n    </Element>\n' % a for a in acts)
           + '</TriggerData>')
    bar = '//' + '-' * 98 + '\n'
    script = ('//' + '=' * 98 + '\n// \n// Generated Map Script\n// \n// Name:   %s\n// \n//' + '=' * 98 + '\n'
              'include "TriggerLibs/NativeLib"\n\n' + bar + '// Library Initialization\n' + bar + 'void InitLibs () {\n    libNtve_InitLib();\n}\n\n'
              + bar + '// Trigger: Melee Initialization\n' + bar + 'trigger gt_MeleeInitialization;\n\n'
              'bool gt_MeleeInitialization_Func (bool testConds, bool runActions) {\n    // Automatic Variable Declarations\n    // Actions\n'
              '    if (!runActions) {\n        return true;\n    }\n\n    MeleeInitResources();\n    MeleeInitUnits();\n    MeleeInitAI();\n'
              '    MeleeInitOptions();\n    return true;\n}\n\n' + bar + 'void gt_MeleeInitialization_Init () {\n'
              '    gt_MeleeInitialization = TriggerCreate("gt_MeleeInitialization_Func");\n    TriggerAddEventMapInit(gt_MeleeInitialization);\n}\n\n'
              + bar + '// Trigger Initialization\n' + bar + 'void InitTriggers () {\n    gt_MeleeInitialization_Init();\n}\n\n'
              + bar + '// Map Initialization\n' + bar + 'void InitMap () {\n    InitLibs();\n    InitTriggers();\n}\n') % map_name
    return xml.encode('utf-8'), script.encode('utf-8'), {'Trigger/Name/%s' % tr: 'Melee Initialization'}
