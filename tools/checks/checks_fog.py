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

def duration_findings(brief, manifest=None, script=''):
    """MIS-DUR-01: a declared duration range alone proves nothing - a brief
    claiming '22-28 min' on a small map whose route plays in ~3 minutes must
    FAIL. The brief therefore declares MAP_SIZE (checked against the manifest
    size), DURATION_EVIDENCE arithmetic (route_units / objective_speed gives
    travel_min; travel + event/hold + combat components sum inside the
    declared range and to at least 20), and ABILITY_EVENTS naming at least
    three distinct abilities/mechanics, each with its event purpose and each
    traceable in the script by ability id or a declared marker= token."""
    brief = brief or ''
    out = []
    m = re.search(r'ESTIMATED_DURATION:\s*(\d+(?:\.\d+)?)\s*(?:-|to)\s*(\d+(?:\.\d+)?)\s*min', brief)
    exc = re.search(r'DURATION_EXCEPTION:\s*(.{20,})', brief)
    lo = hi = None
    if not m:
        out.append(F('Design_Brief.md declares no ESTIMATED_DURATION: <lo>-<hi> min; '
                     'campaign missions default to 20-30 minutes with declared '
                     'duration evidence (MIS-DUR-01)'))
    else:
        lo, hi = float(m.group(1)), float(m.group(2))
        if lo > hi:
            out.append(F('ESTIMATED_DURATION %g-%g min is inverted (lo > hi) (MIS-DUR-01)'
                         % (lo, hi)))
        if lo < 20:
            out.append(F('estimated duration %g-%g min starts below the campaign norm '
                         'of 20 minutes; a short A-to-B walk is not a campaign mission '
                         '(MIS-DUR-01)' % (lo, hi)))
        if hi > 30 and not exc:
            out.append(F('estimated duration %g-%g min exceeds the campaign norm 20-30 '
                         'minutes and no DURATION_EXCEPTION reason is declared (MIS-DUR-01)'
                         % (lo, hi)))
    # MAP_SIZE must match the manifest size of the shipped map.
    size = (manifest or {}).get('size')
    ms = re.search(r'MAP_SIZE:\s*(\d+)\s*[xX]\s*(\d+)', brief)
    if not ms:
        out.append(F('Design_Brief.md declares no MAP_SIZE: <W>x<H>; duration evidence '
                     'must name the map size it was estimated for (MIS-DUR-01)'))
    elif not (isinstance(size, (list, tuple)) and len(size) == 2):
        out.append(F('manifest carries no size [W, H]: declared MAP_SIZE %sx%s cannot be '
                     'verified against the shipped map (MIS-DUR-01)'
                     % (ms.group(1), ms.group(2))))
    elif (int(ms.group(1)), int(ms.group(2))) != (int(size[0]), int(size[1])):
        out.append(F('declared MAP_SIZE %sx%s does not match the manifest map size %sx%s: '
                     'the duration estimate was made for a different map (MIS-DUR-01)'
                     % (ms.group(1), ms.group(2), size[0], size[1])))
    # DURATION_EVIDENCE arithmetic.
    ev = re.search(r'DURATION_EVIDENCE:\s*(.+)', brief)
    total = None
    if not ev:
        out.append(F('Design_Brief.md declares no DURATION_EVIDENCE: route_units=<n> '
                     'objective_speed=<units/s> travel_min=<n> event_min=<n> (or '
                     'hold_min=<n>) combat_min=<n>; a duration range without '
                     'route/event arithmetic is not evidence (MIS-DUR-01)'))
    else:
        nums = dict((k, float(v)) for k, v in
                    re.findall(r'(\w+)\s*=\s*(\d+(?:\.\d+)?)', ev.group(1)))
        for key in ('route_units', 'objective_speed', 'travel_min', 'combat_min'):
            if key not in nums:
                out.append(F('DURATION_EVIDENCE declares no %s=<number> (MIS-DUR-01)' % key))
        if 'event_min' not in nums and 'hold_min' not in nums:
            out.append(F('DURATION_EVIDENCE declares neither event_min=<number> nor '
                         'hold_min=<number>: scripted events/holds are part of the '
                         'duration evidence (MIS-DUR-01)'))
        speed = nums.get('objective_speed')
        if speed is not None and not 0.3 <= speed <= 6.0:
            out.append(F('DURATION_EVIDENCE objective_speed=%g units/s is outside the '
                         'plausible objective-unit speed range 0.3-6.0; travel time '
                         'cannot be inflated with a fictional speed (MIS-DUR-01)' % speed))
        if all(k in nums for k in ('route_units', 'objective_speed', 'travel_min')) \
                and speed:
            expect = nums['route_units'] / speed / 60.0
            if abs(nums['travel_min'] - expect) > max(0.5, 0.2 * expect):
                out.append(F('DURATION_EVIDENCE travel_min=%g is inconsistent with '
                             'route_units=%g at objective_speed=%g: route/speed/60 = '
                             '%.1f min (tolerance max(0.5, 20%%)) (MIS-DUR-01)'
                             % (nums['travel_min'], nums['route_units'], speed, expect)))
        parts = [nums[k] for k in ('travel_min', 'event_min', 'hold_min', 'combat_min')
                 if k in nums]
        if parts and any(v <= 0 for v in parts):
            out.append(F('DURATION_EVIDENCE components must all be positive minutes '
                         '(MIS-DUR-01)'))
        if 'travel_min' in nums and 'combat_min' in nums \
                and ('event_min' in nums or 'hold_min' in nums):
            total = sum(parts)
            if total < 20:
                out.append(F('DURATION_EVIDENCE components sum to %.1f min, below the '
                             '20-minute campaign norm, whatever range is claimed '
                             '(MIS-DUR-01)' % total))
            if lo is not None and not lo - 0.01 <= total <= hi + 0.01:
                out.append(F('DURATION_EVIDENCE components sum to %.1f min, outside the '
                             'declared ESTIMATED_DURATION %g-%g min: the estimate does '
                             'not match its own arithmetic (MIS-DUR-01)' % (total, lo, hi)))
    # ABILITY_EVENTS: >=3 distinct abilities/mechanics, purpose, script trace.
    entries = []
    for line in re.findall(r'ABILITY_EVENTS:\s*(.+)', brief):
        entries += [e.strip() for e in line.split(';') if e.strip()]
    if not entries:
        out.append(F('Design_Brief.md declares no ABILITY_EVENTS: <ability/mechanic id> '
                     ':: <event purpose> entries (at least 3 distinct, separated by '
                     '";"); varied ability/mechanic events are part of a full-length '
                     'campaign mission (MIS-DUR-01)'))
    else:
        seen = {}
        for entry in entries:
            head, _, purpose = entry.partition('::')
            aid = head.strip().split()[0] if head.strip() else ''
            marker = re.search(r'marker=(\w+)', entry)
            if not aid or len(purpose.split()) < 3:
                out.append(F('ABILITY_EVENTS entry %r names no ability/mechanic id with '
                             'an event purpose of 3+ words after "::" (MIS-DUR-01)' % entry))
                continue
            if aid.lower() in seen:
                out.append(F('ABILITY_EVENTS repeats %s: the 3+ entries must be distinct '
                             'abilities/mechanics (MIS-DUR-01)' % aid))
                continue
            seen[aid.lower()] = aid
            token = marker.group(1) if marker else aid
            if token not in (script or ''):
                out.append(F('ABILITY_EVENTS %s is not traceable in the script: neither '
                             'the ability id nor a declared marker=%s token appears in '
                             'MapScript.galaxy, so the event does not exist in the map '
                             '(MIS-DUR-01)' % (aid, token)))
        if len(seen) < 3:
            out.append(F('ABILITY_EVENTS names only %d distinct abilit%s/mechanic%s; at '
                         'least 3 distinct ability/mechanic events are required '
                         '(MIS-DUR-01)'
                         % (len(seen), 'y' if len(seen) == 1 else 'ies',
                            '' if len(seen) == 1 else 's')))
    if out:
        return out
    return [P('estimated duration %g-%g min on %sx%s map, evidence components sum to '
              '%.1f min (route/speed travel consistent), %d distinct ability/mechanic '
              'events traceable in script%s'
              % (lo, hi, ms.group(1), ms.group(2), total, len(seen),
                 ' (exception declared)' if exc and hi > 30 else ''))]

@check('mission_duration', ['MIS-DUR-01'], 'static', kinds=('mission',))
def mission_duration(c):
    manifest = dict(c.manifest or {})
    if not manifest.get('size') and c.mi:
        manifest['size'] = [c.mi['width'], c.mi['height']]
    return duration_findings(c.text('Design_Brief.md') or '', manifest, c.script)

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


def minimap_readability_findings(files, width=0):
    """Large campaign maps: shipped Minimap.tga must not be one flat sheet.
    Quantised terrain colours: largest non-water/black colour bin <=35% and
    at least 8 colour bins above 1% (route/aprons/nests/coast distinct)."""
    if width and width < 160:
        return [P('minimap readability not required below 160 map width (%d)' % width)]
    data=None
    for name,blob in (files or {}).items():
        if name.replace('\\','/').lower().endswith('minimap.tga'):
            data=blob;break
    if not data:
        return [F('no Minimap.tga shipped: delivery minimap readability cannot be verified (MIS-FOG-01)')]
    try:
        import io
        from PIL import Image
        import numpy as np
        a=np.array(Image.open(io.BytesIO(data)).convert('RGB'))
    except Exception as e:
        return [F('Minimap.tga does not parse (%s): minimap readability cannot be verified (MIS-FOG-01)' % e)]
    q=(a//32).reshape(-1,3)
    # Exclude black surround and deep-blue water/void bins.
    keep=np.array([not (tuple(x)==(0,0,0) or (x[2]>=2 and x[2]>x[0]+1 and x[2]>x[1])) for x in q])
    q=q[keep]
    if len(q)<1000:
        return [F('Minimap.tga is almost all black/water: terrain places and routes are not readable (MIS-FOG-01)')]
    vals,counts=np.unique(q,axis=0,return_counts=True)
    shares=counts/len(q); largest=float(shares.max()); bins=int((shares>0.01).sum())
    out=[]
    if largest>0.35:
        out.append(F('Minimap.tga is one flat terrain sheet: largest terrain colour covers %.0f%% of land (limit 35%%); paint route, aprons, nests, coast and plateaus distinctly (MIS-FOG-01)' % (largest*100)))
    if bins<8:
        out.append(F('Minimap.tga has only %d terrain colour bins above 1%% (need 8): places/routes/relays do not read (MIS-FOG-01)' % bins))
    return out or [P('minimap readable: largest terrain colour %.0f%% of land, %d colour bins above 1%%' % (largest*100,bins))]

@check('minimap_readability', ['MIS-FOG-01'], 'static', kinds=('mission',))
def minimap_readability(c):
    return minimap_readability_findings(c.files, (c.mi or {}).get('width',0))
