"""Campaign black-mask fog and black opening cover (MIS-FOG-01).

The MapInfo fog string is the Unexplored Areas Fog-of-War data id the editor
writes: 'Black' is Black Mask, 'BlackNoUnhide' is Black Mask (Reduced
Radius). 'Dark' does not select black mask - the game falls back to the
multiplayer grey mask showing the whole terrain - so the check parses the
shipped MapInfo binary instead of trusting a rule string. The mission also
opens all black until the first cinematic (black cover at map init), and no
script path may reveal/explore the entire map or disable mask/fog outside
cinematic/spoiler handling, else black mask is defeated after the intro."""
import os, re, sys
from checks import check, P, F, ROOT
sys.path.insert(0, os.path.join(ROOT, 'tools', 'lib'))
from sc2forge import mapinfo as _mapinfo

BLACK_FOG = ('Black', 'BlackNoUnhide')

def fog_findings(files, script):
    out = []
    data = None
    for name, blob in (files or {}).items():
        if name.replace('\\', '/').lower().endswith('mapinfo'):
            data = blob if isinstance(blob, bytes) else str(blob).encode('latin-1', 'replace')
            break
    if data is None:
        out.append(F('no MapInfo in the archive: the effective Unexplored Areas fog '
                     'setting cannot be verified (MIS-FOG-01)'))
    else:
        try:
            fog = _mapinfo.parse(data)['fog']
        except Exception as e:
            out.append(F('MapInfo does not parse (%s): the effective fog setting cannot '
                         'be verified (MIS-FOG-01)' % e))
            fog = None
        if fog is not None and fog not in BLACK_FOG:
            out.append(F('MapInfo fog is %r, not black mask: the Unexplored Areas '
                         'Fog-of-War data id for Black Mask is \'Black\' (reduced radius '
                         '\'BlackNoUnhide\'); %r falls back to multiplayer grey mask '
                         'showing the whole terrain in game (MIS-FOG-01)' % (fog, fog)))
    s = script or ''
    # Black opening: cover applied in vsf_MissionInit before difficulty/intro.
    m = re.search(r'void\s+vsf_MissionInit\s*\(\s*\)\s*\{(.*?)\n\}', s, re.S)
    init = m.group(1) if m else ''
    if 'CinematicFade(false' not in init:
        out.append(F('mission does not open all black: vsf_MissionInit applies no black '
                     'CinematicFade cover before the difficulty dialog/intro cinematic '
                     '(all black until the first cinematic, then black-mask fog) (MIS-FOG-01)'))
    # No whole-map reveal/explore or mask/fog disable outside spoiler handling.
    # Spoiler reveal lives in vsf_MainSpoilerApply (test run only); strip it.
    body = re.sub(r'void\s+vsf_MainSpoilerApply\s*\(\s*\)\s*\{.*?\n\}', '', s, flags=re.S)
    for pat, what in ((r'VisRevealArea\s*\([^;]*RegionEntireMap', 'reveals the entire map'),
                      (r'VisExploreArea\s*\([^;]*RegionEntireMap[^;]*,\s*true', 'explores the entire map'),
                      (r'VisEnable\s*\(\s*c_visType(?:Mask|Fog)\s*,\s*false', 'disables mask/fog')):
        if re.search(pat, body):
            out.append(F('script %s outside spoiler handling: that defeats black-mask '
                         'fog after the intro cinematic (MIS-FOG-01)' % what))
    if out:
        return out
    return [P('MapInfo fog Black (black mask), black opening cover at map init, '
              'no whole-map reveal or mask/fog disable outside spoiler handling')]

@check('campaign_fog', ['MIS-FOG-01'], 'static', kinds=('mission',))
def campaign_fog(c):
    return fog_findings(c.files, c.script)

# Research-gated abilities of commonly fielded units: ability reads as a dead
# button unless the research is granted at start or the ability is hidden.
RESEARCH_ABILITIES = {
    'Zealot': ('Charge', 'Charge'), 'Stalker': ('Blink', 'BlinkTech'),
    'Adept': ('Resonating Glaives', 'AdeptPiercingAttack'),
    'Marine': ('Stimpack', 'Stimpack'), 'Marauder': ('Concussive Shells', 'ConcussiveShells'),
    'Reaper': ('KD8 Charge', 'KD8Charge'), 'Ghost': ('Cloak', 'PersonalCloaking'),
    'Banshee': ('Cloak', 'BansheeCloak'), 'DarkTemplar': ('Shadow Stride', 'DarkTemplarBlinkUpgrade'),
    'Zergling': ('Metabolic Boost', 'zerglingmovementspeed'),
    'Roach': ('Glial Reconstitution', 'GlialReconstitution'),
    'Hydralisk': ('Muscular Augments', 'HydraliskSpeedUpgrade'),
}

def tech_availability_findings(objects_xml, script, brief):
    import xml.etree.ElementTree as ET
    granted = set(re.findall(r'TechTreeUpgradeAddLevel\(\s*1\s*,\s*"([^"]+)"', script or ''))
    hidden = set(re.findall(r'TECH_HIDDEN:\s*(\w+)', brief or ''))
    types = set()
    try:
        root = ET.fromstring(objects_xml or '')
        for el in list(root.iter('Unit')) + list(root.iter('ObjectUnit')):
            if el.get('Player') == '1' and el.get('UnitType'):
                types.add(el.get('UnitType'))
    except Exception:
        return [F('tech availability cannot be verified: Objects does not parse (MIS-TECH-07)')]
    out = []
    for unit in sorted(types):
        if unit in RESEARCH_ABILITIES:
            ability, upgrade = RESEARCH_ABILITIES[unit]
            if upgrade not in granted and unit not in hidden:
                out.append(F('fielded %s shows %s but research %s is neither granted at '
                             'start (TechTreeUpgradeAddLevel) nor declared hidden '
                             '(TECH_HIDDEN: %s in Design_Brief.md): dead button '
                             '(MIS-TECH-07)' % (unit, ability, upgrade, unit)))
    if out:
        return out
    return [P('every fielded unit research ability is granted at start or declared '
              'hidden (%d player unit types checked)' % len(types))]

@check('tech_availability', ['MIS-TECH-07'], 'static', kinds=('mission',))
def tech_availability(c):
    return tech_availability_findings(c.files.get('Objects', b'').decode('utf-8', 'replace'), c.script,
                                      c.text('Design_Brief.md') or '')

def duration_findings(brief):
    m = re.search(r'ESTIMATED_DURATION:\s*(\d+)\s*(?:-|to)\s*(\d+)\s*min', brief or '')
    exc = re.search(r'DURATION_EXCEPTION:\s*(.{20,})', brief or '')
    if not m:
        return [F('Design_Brief.md declares no ESTIMATED_DURATION: <lo>-<hi> min with '
                  'route/event arithmetic; campaign missions default to 20-30 minutes '
                  '(MIS-DUR-01)')]
    lo, hi = int(m.group(1)), int(m.group(2))
    if (lo < 20 or hi > 30) and not exc:
        return [F('estimated duration %d-%d min is outside the campaign norm 20-30 '
                  'minutes and no DURATION_EXCEPTION reason is declared (MIS-DUR-01)'
                  % (lo, hi))]
    return [P('estimated duration %d-%d min within campaign norm 20-30%s'
              % (lo, hi, ' (exception declared)' if exc and (lo < 20 or hi > 30) else ''))]

@check('mission_duration', ['MIS-DUR-01'], 'static', kinds=('mission',))
def mission_duration(c):
    return duration_findings(c.text('Design_Brief.md') or '')

def objective_protection_findings(manifest, brief):
    declared = re.search(r'OBJECTIVE_PROTECTION:\s*(.{20,})', brief or '')
    setup = (manifest or {}).get('unit_setup') or []
    invuln = [u for u in setup if len(u) > 2 and u[2]]
    defended = declared and re.search(r'cannon|defen[cs]e|battery', declared.group(1), re.I)
    if declared and not invuln and not defended:
        return [F('brief declares OBJECTIVE_PROTECTION but no placed unit is '
                  'invulnerable in unit_setup: objective structures can be destroyed '
                  'by enemy AI before the player reaches them (MIS-OBJ-04)')]
    if declared:
        return [P('objective structures protected: %d invulnerable placed units%s, declared in brief' % (len(invuln), ' plus declared allied defence' if defended else ''))]
    return [P('no objective-structure protection declared (none needed or enemy-owned)')]

@check('objective_protection', ['MIS-OBJ-04'], 'static', kinds=('mission',))
def objective_protection(c):
    return objective_protection_findings(c.manifest, c.text('Design_Brief.md') or '')
