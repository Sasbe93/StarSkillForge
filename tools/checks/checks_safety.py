"""Mission safety and remake fidelity checks (playtest feedback, The Long Dusk SC2 playtest; sc2forge/safety.py).

speaker_gender (MIS-VOICE-04), speaker_registry (MIS-VOICE-06), rescue_safety (MIS-RESCUE-01), repair_site (MIS-RESCUE-02), custom_stats (MIS-CUSTOM-05),
remake_area (GEN-REMAKE-01). Static only: positions, alliances in the script and areas, not engine behaviour."""
import re, math
import numpy as np
import checks as K
from checks import check, P, F, W
from sc2forge import safety as S, analysis as A, lanes

def _teams(c): return {int(p['id']): p for p in c.manifest.get('players', [])}

def _walk(c):
    lv, hg = c.map.heightmap(); lv = np.asarray(lv, int)
    return lanes.walk_cells(lv, hg, c.res, c.mi['playable']), A.walkable(lv, hg), A.cell_levels(lv)

def _path(walk, a, b, air):
    if air:
        n = int(math.hypot(b[0] - a[0], b[1] - a[1])) + 1
        return [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(n + 1)]
    r = lanes.mission_route(walk, a, b, (), end_r=0.0)
    return [(x + 0.5, y + 0.5) for x, y in r['path']]

def _mind(path, pts):
    if not path or not pts: return float('inf')
    P_ = np.asarray(path, float); Q = np.asarray(pts, float)
    return float(np.sqrt(((P_[:, None, :] - Q[None, :, :]) ** 2).sum(-1)).min())

@check('speaker_gender', ['MIS-VOICE-04'], 'static', kinds=('mission',))
def speaker_gender(c):
    """Every speaker declares a gender (MapProject.speaker); the portrait unit (data/portrait_gender.json, sourced) and
    the TTS voice (Kokoro id af_/am_...) both match it. Women never speak through a male portrait or voice, men never
    through a female one."""
    lines = c.manifest.get('lines') or []
    if not lines: return [P('no voiced lines')]
    out = []; seen = {}
    for l in lines: seen.setdefault((l.get('speaker'), l.get('unit'), l.get('voice'), l.get('gender')), l['id'])
    for (who, unit, voice, g), lid in seen.items():
        if not g: out.append(F('%s (%s) has no declared gender: declare it with MapProject.speaker(name, unit, voice, gender)' % (who, lid))); continue
        for b in S.speaker_problems(unit, voice, g): out.append(F('%s: %s' % (who, b)))
    return out or [P('%d speakers: portrait and voice match the declared gender (%s)' % (len(seen), ', '.join('%s %s' % (k[0], k[3]) for k in seen)))]

@check('speaker_registry', ['MIS-VOICE-06', 'SC2-FROM-BW-SPEAKER-FITS'], 'static', kinds=('mission',))
def speaker_registry(c):
    """Every dialogue speaker is registered and introduced, and the portrait fits the character: the brief
    SPEAKERS registry (race, faction, importance, portrait unit, introduction beat) agrees with the build
    script's MapProject.speaker() declarations in the manifest; every say() speaker is declared and speaks
    through one portrait; the portrait unit's race/faction (data/portrait_race.json, skin variants and custom
    parents resolved) matches the character - a Zerg broodmother never speaks through a Terran pilot portrait;
    major/recurring characters carry an introduction beat (a dialogue line naming them at or before their
    first line, a visual/objective/briefing beat, or where an earlier chapter introduced them), minor extras
    speak at most 2 lines. A deliberate mismatch (disguise, possession, stolen voice) needs a speaker-specific
    SPEAKER_PORTRAIT_OK story reason in the brief and portrait_exception= in speaker()."""
    lines = c.manifest.get('lines') or []
    if not lines and not c.manifest.get('speakers'): return [P('no voiced lines')]
    probs = S.speaker_registry_problems(c.manifest, c.text('Design_Brief.md'))
    if probs: return [F(p) for p in probs]
    names = sorted({l.get('speaker') for l in lines})
    return [P('%d speakers registered and introduced, portrait race/faction fits (%s)' % (len(names), ', '.join(names)))]

@check('rescue_safety', ['MIS-RESCUE-01'], 'static', kinds=('mission',))
def rescue_safety(c):
    """Rescuable and allied scripted units are safe until the player reaches them: no unit of a hostile player stands
    within THREAT_R cells, and no declared attack-wave path passes within THREAT_R - unless that hostile player holds
    fire on them by script (MapProject.rescuable: passive alliance in vsf_RescueInit_*, called at mission start)."""
    T = _teams(c); user = [p for p, d in T.items() if d.get('control') == 'user']
    if not user: return [W('no user player')]
    ut = T[user[0]]['team']
    allied = [p for p, d in T.items() if d['team'] == ut and d.get('control') != 'user']
    rescues = {r['player']: r for r in c.manifest.get('safety') or [] if r['kind'] == 'rescue'}
    out = []; ok = []; walk = None
    for p in allied:
        mine = [(u['x'], u['y']) for u in c.units if u['player'] == str(p) and u not in c.res]
        if not mine: continue
        r = rescues.get(p); covered = set()
        if r:
            if r['init'] not in c.script: out.append(F('%s: %s is never called (the enemies would not hold fire)' % (r['name'], r['init'])))
            else:
                for h in r['passive']:
                    if re.search(r'PlayerSetAlliance\(%d, c_allianceIdPassive, %d, true\)' % (h, p), c.script): covered.add(h)
        foes = [u for u in c.units if u['player'] and int(u['player']) in T and T[int(u['player'])]['team'] != ut
                and int(u['player']) not in covered and u not in c.res]
        near = [(u['type'], int(u['player']), round(_mind([(u['x'], u['y'])], mine), 1)) for u in foes]
        near = [n_ for n_ in near if n_[2] < S.THREAT_R]
        if near: out.append(F('player %d (%s) has %d hostile units within %.0f cells before the rescue, e.g. %s: declare MapProject.rescuable (enemies hold fire until the player arrives) or move them' % (p, T[p]['name'], len(near), S.THREAT_R, near[:3])))
        for wp in c.manifest.get('wave_paths') or []:
            if wp['player'] in covered: continue
            if walk is None: walk = _walk(c)[0]
            d = _mind(_path(walk, wp['a'], wp['b'], wp.get('air')), mine)
            if d < S.THREAT_R: out.append(F('wave path %s (player %d) passes %.0f cells from player %d (%s) before the rescue' % (wp['name'], wp['player'], d, p, T[p]['name'])))
        ok.append('%s: %s' % (T[p]['name'], 'enemies hold fire until the player arrives' if covered else 'no enemy within reach'))
    if not allied: return [P('no allied scripted players')]
    if not (c.manifest.get('wave_paths')): out.append(W('no wave paths declared (MapProject.wave_path): scripted waves are not measured'))
    return out or [P('; '.join(ok))]

@check('repair_site', ['MIS-RESCUE-02'], 'static', kinds=('mission',))
def repair_site(c):
    """A wreck to repair is safe until the player commits: no unit stands on the site (a wreck is a model until
    repaired, never a unit enemies can destroy), only the declared guard players are within THREAT_R, and no declared
    attack-wave path passes within THREAT_R."""
    sites = [r for r in c.manifest.get('safety') or [] if r['kind'] == 'repair']
    if not sites: return [P('no repair sites')]
    T = _teams(c); ut = [d['team'] for d in T.values() if d.get('control') == 'user'][0]; out = []; walk = None
    for s in sites:
        x, y = s['center']
        on = [u['type'] for u in c.units if u not in c.res and u['player'] and int(u['player']) in T and T[int(u['player'])]['team'] == ut and math.hypot(u['x'] - x, u['y'] - y) < 4]
        if on: out.append(F('%s: %s stands on the repair site - use a wreck model until it is repaired' % (s['name'], on)))
        foes = [(u['type'], int(u['player'])) for u in c.units if u['player'] and int(u['player']) in T and T[int(u['player'])]['team'] != ut
                and int(u['player']) not in s['guards'] and u not in c.res and math.hypot(u['x'] - x, u['y'] - y) < S.THREAT_R]
        if foes: out.append(F('%s: %d non-guard enemy units within %.0f cells, e.g. %s' % (s['name'], len(foes), S.THREAT_R, foes[:3])))
        if s.get('wreck_model') and s['wreck_model'] not in c.script: out.append(F('%s: wreck model %s is not created in the script' % (s['name'], s['wreck_model'])))
        for wp in c.manifest.get('wave_paths') or []:
            if walk is None: walk = _walk(c)[0]
            d = _mind(_path(walk, wp['a'], wp['b'], wp.get('air')), [(x, y)])
            if d < S.THREAT_R: out.append(F('%s: wave path %s passes %.0f cells from the repair site' % (s['name'], wp['name'], d)))
    return out or [P('%d repair sites: wreck model, guards only, no wave path within %.0f cells' % (len(sites), S.THREAT_R))]

UNIT_WORDS = ('life', 'armo', 'weapon', 'speed', 'cost', 'abilit')

@check('speaker_talk_anim', ['MIS-VOICE-05'], 'static', kinds=('mission',))
def speaker_talk_anim(c):
    """Every voiced line's portrait talks: the speaker unit has a stock talking portrait (data/portrait_talk.json:
    facial FXAPortrait or plain Portrait with a Talk sequence; a custom unit counts through its parent), and the
    dialogue runtime drives it - vsf_SayFrom sends the transmission without waiting, starts vsf_PortraitTalk(...,
    true) ("AnimPlay Talk Talk PlayForever" on the portrait actor), waits for the line, then clears it (AnimClear Talk).
    TTS lines carry no facial data, so without this the portrait stands still (playtest feedback)."""
    lines = c.manifest.get('lines') or []
    if not lines: return [P('no voiced lines')]
    PT = S.portrait_talk(); par = {m_['id']: m_.get('parent') for m_ in c.manifest.get('custom') or [] if m_.get('kind') == 'unit'}
    out = []; kinds = {}
    for u in sorted({l['unit'] for l in lines}):
        base = u
        while base in par and base not in PT: base = par[base]
        if base not in PT: out.append(F('speaker unit %s has no known talking portrait (data/portrait_talk.json): pick a unit whose portrait talks' % u)); continue
        kinds[u] = PT[base]['class']
    sc = c.script
    fn = re.search(r'void vsf_PortraitTalk \(int p, bool on\) \{(.*?)\n\}', sc, re.S)
    if not fn or 'AnimPlay Talk Talk PlayForever' not in fn.group(1) or 'AnimClear Talk' not in fn.group(1) or 'ActorFromPortrait(p)' not in fn.group(1):
        out.append(F('vsf_PortraitTalk is missing or does not send AnimPlay/AnimClear Talk to the portrait actor'))
    say = re.search(r'void vsf_SayFrom \(.*?\n\}', sc, re.S)
    if not say: out.append(F('vsf_SayFrom (dialogue runtime) is missing'))
    else:
        b = say.group(0); on = b.find('vsf_PortraitTalk(vsf_sayPortrait, true)'); w = b.find('Wait(duration + 0.5, c_timeReal)'); off = b.find('vsf_PortraitTalk(vsf_sayPortrait, false)')
        if not (0 <= on < w < off): out.append(F('vsf_SayFrom does not start the Talk animation before the bounded line wait and clear it after'))
        if re.search(r'c_transmissionDurationSet, true,', b): out.append(F('vsf_SayFrom sends the transmission with waitUntilDone=true, so the Talk animation would start after the line'))
    return out or [P('%d speaker portraits talk (%s); vsf_SayFrom plays Talk for each line and returns to Stand' % (len(kinds), ', '.join('%s %s' % kv for kv in sorted(kinds.items()))))]

@check('custom_power', ['MIS-CUSTOM-06'], 'static', kinds=('mission',))
def custom_power(c):
    """A custom building cloned from a power-using Protoss structure (data/power_users.json) must not show "Unpowered":
    remove the PowerUser behaviour (custom_unit remove_behaviors) or declare power_reason (the story reason, and the
    unit then needs a Pylon field or the brief explains the Unpowered label)."""
    PU = S.power_users(); meta = [m_ for m_ in c.manifest.get('custom') or [] if m_.get('kind') == 'unit' and not m_.get('morph_of')]
    par = {m_['id']: m_.get('parent') for m_ in meta}; out = []; n = 0
    for m_ in meta:
        base = m_['id']
        while base in par and base not in PU: base = par[base]
        b = PU.get(base)
        if not b: continue
        n += 1
        if b not in (m_.get('removed_behaviors') or []) and not (m_.get('power_reason') or '').strip():
            out.append(F('%s (from %s) keeps %s and shows "Unpowered" away from a Pylon: remove_behaviors=[%r] or declare power_reason' % (m_['id'], m_['parent'], b, b)))
        pr = (m_.get('power_reason') or '').lower()
        if 'exception' in pr or 'anywhere' in pr or 'power field' in pr:
            gs = ''
            for fn, data in c.files.items():
                if fn.endswith('GameStrings.txt'):
                    gs += data.decode('utf-8', 'replace') if isinstance(data, bytes) else str(data)
            mine = '\n'.join(l for l in gs.splitlines() if m_['id'] in l).lower()
            if 'no pylon' not in mine or 'power field' not in mine:
                out.append(F('%s declares a power exception (%r) but its build tooltip/catalogue text does not '
                             'explain no Pylon needed + generates a power field where the player decides '
                             '(MIS-CUSTOM-06)' % (m_['id'], m_.get('power_reason'))))
    return out or [P('%d custom power-user buildings: power removed or declared' % n if n else 'no custom power-user buildings')]

@check('custom_stats', ['MIS-CUSTOM-05'], 'static', kinds=('mission',))
def custom_stats(c):
    """Every custom unit has deliberate, documented stats: a 'CUSTOM_STATS: <id>: ...' line in Design_Brief.md that
    covers life, armour, weapons, speed, cost and abilities (each kept stock or changed, with the reason for the
    mission's place in the campaign). Every custom behaviour has a CUSTOM_STATS line too."""
    meta = [m_ for m_ in c.manifest.get('custom') or [] if m_.get('kind') in ('unit', 'behavior') and not m_.get('morph_of')]
    if not meta: return [P('no custom units')]
    bt = c.text('Design_Brief.md') or ''
    doc = {m_.group(1): m_.group(2) for m_ in re.finditer(r'^CUSTOM_STATS:\s*(\w+)\s*:\s*(.+)$', bt, re.M)}
    for m_ in meta:   # custom_unit(stats=...) carries the same text in the map (brief line wins when both exist)
        if m_.get('stats') and m_['id'] not in doc: doc[m_['id']] = m_['stats']
    out = []
    for m_ in meta:
        t = doc.get(m_['id'])
        if not t: out.append(F('%s %s has no CUSTOM_STATS line in Design_Brief.md' % (m_['kind'], m_['id']))); continue
        if m_['kind'] == 'unit':
            miss = [w for w in UNIT_WORDS if w not in t.lower()]
            if miss: out.append(F('CUSTOM_STATS %s does not cover %s' % (m_['id'], ', '.join(miss))))
        elif len(t) < 30: out.append(F('CUSTOM_STATS %s is too short to explain the values' % m_['id']))
    return out or [P('%d custom units/behaviours with documented stats' % len(meta))]

@check('remake_area', ['GEN-REMAKE-01'], 'static', kinds=('mission',))
def remake_area(c):
    """A remake keeps the source's space: the walkable top of every source plateau (SC2 components of its level that
    overlap the source top) and the walkable ground around every base are %d-%d %% of the source's walkable tiles."""
    ar = c.manifest.get('remake') or []
    if not ar: return [P('not a remake')]
    walkc, walk, cl = _walk(c); lo, hi = S.REMAKE_BAND; out = []; ok = []
    for a in ar:
        if a['kind'] == 'plateau': n = S.sc2_plateau_area(walk, cl, S.unruns(a['cells'], walk.shape), a['level'])[0]
        else: n = S.sc2_disc_area(walk, a['center'][0], a['center'][1], a['r'])
        q = n / float(a['src_walk'])
        (ok if lo <= q <= hi else out).append('%s %d/%d = %d %%' % (a['name'], n, a['src_walk'], round(100 * q)))
    return [F('outside %d-%d %% of the source: %s' % (lo * 100, hi * 100, '; '.join(out)))] if out else [P('%d areas within %d-%d %%: %s' % (len(ar), lo * 100, hi * 100, '; '.join(ok)))]
remake_area.__doc__ = remake_area.__doc__ % (95, 115)
