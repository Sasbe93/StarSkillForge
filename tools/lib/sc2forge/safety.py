"""Mission safety and remake fidelity helpers (playtest feedback, The Long Dusk SC2 playtest).

- Speakers (MIS-VOICE-04): every speaker declares a gender; the portrait unit and the TTS voice must match it.
- Speaker registry (MIS-VOICE-06): every speaker declares race/faction, importance and an introduction beat in the
  brief (SPEAKERS:) and in MapProject.speaker(); the portrait unit's race/faction (data/portrait_race.json) must
  match the character, and major/recurring characters are introduced before they carry dialogue.
- Rescues (MIS-RESCUE-01): rescuable / allied scripted units must be safe until the player arrives - the enemy players
  hold fire (passive alliance) until a player unit comes near, then only the declared siege players turn hostile.
- Repair sites (MIS-RESCUE-02): a wreck to repair is a model (not a unit enemies can kill), with only declared guards
  and no wave path within reach before the player commits.
- Remakes (GEN-REMAKE-01): the walkable top of every source plateau (and the ground around every base) is 95-115 % of
  the source's walkable tiles.
Static only: proves placement, alliances in the script and areas, not the engine's behaviour."""
import json, os, re
import numpy as np

THREAT_R = 13.0          # cells: stock unit Sight is 8-11 for almost every unit (Blizzard UnitData), +2 for group spread
REMAKE_BAND = (0.95, 1.15)
_PG = None
_PT = None
_PU = None
_PR = None

def portrait_talk():
    """Unit -> {'model', 'class': facial|sequence, 'stand_in'} (data/portrait_talk.json, MIS-VOICE-05)."""
    global _PT
    if _PT is None: _PT = json.load(open(os.path.join(os.path.dirname(__file__), 'data', 'portrait_talk.json')))['units']
    return _PT

def power_users():
    """Stock unit -> its CBehaviorPowerUser id (data/power_users.json, MIS-CUSTOM-06)."""
    global _PU
    if _PU is None: _PU = json.load(open(os.path.join(os.path.dirname(__file__), 'data', 'power_users.json')))['units']
    return _PU

def portrait_genders():
    global _PG
    if _PG is None: _PG = json.load(open(os.path.join(os.path.dirname(__file__), 'data', 'portrait_gender.json')))['units']
    return _PG

def voice_gender(voice):
    m = re.match(r'^[a-z]([fm])_', voice or '')
    return {'f': 'female', 'm': 'male'}[m.group(1)] if m else None

def speaker_problems(unit, voice, gender):
    out = []
    if gender not in ('female', 'male'): return ['gender must be "female" or "male" (got %r)' % (gender,)]
    pg = (portrait_genders().get(unit) or {}).get('gender')
    if pg is None: out.append('portrait %s has no known gender (add it to data/portrait_gender.json with a source)' % unit)
    elif pg != gender: out.append('portrait %s is %s, speaker is %s' % (unit, pg, gender))
    vg = voice_gender(voice)
    if vg is None: out.append('voice %s has no gender in its id' % voice)
    elif vg != gender: out.append('voice %s is %s, speaker is %s' % (voice, vg, gender))
    return out

# ---- voice fit (MIS-VOICE-07): gender/race/age/role/fx registry ----
SPEAKER_AGES = ('young', 'adult', 'old', 'ancient')
VOICE_FX = ('protoss', 'zerg', 'terran-radio', 'none')
_RACE_FX = {'protoss': 'protoss', 'zerg': 'zerg'}

def voice_fit_problems(race, age, role, fx):
    """Declared age/role/fx must exist and the fx must fit the race: a Zerg broodmother never
    sounds like an unprocessed human, a Protoss never like a plain Terran (MIS-VOICE-07)."""
    out = []
    if age not in SPEAKER_AGES: out.append('age must be one of %s (got %r)' % ('/'.join(SPEAKER_AGES), age))
    if not role or len(str(role)) < 3: out.append('role must name the character role (executor, engineer, broodmother, ...)')
    if fx not in VOICE_FX: out.append('fx must be one of %s (got %r)' % ('/'.join(VOICE_FX), fx))
    want = _RACE_FX.get((race or '').lower())
    if want and fx != want:
        out.append('%s speaker needs fx=%s voice treatment, declared fx=%r: the voice must fit the race' % (race, want, fx))
    if (race or '').lower() == 'terran' and fx in ('protoss', 'zerg'):
        out.append('terran speaker with fx=%s: human voices stay human (none or terran-radio)' % fx)
    return out

# ---- speaker registry (MIS-VOICE-06, check speaker_registry) ----
SPEAKER_RACES = ('terran', 'protoss', 'zerg', 'hybrid', "xel'naga", 'neutral')
SPEAKER_IMPORTANCE = ('major', 'recurring', 'minor')
_GENERIC_SPEAKER = re.compile(r'^(speaker|unknown|narrator|voice|computer|adjutant voice|transmission|'
                              r'marine|zealot|zergling|worker|officer|commander|executor|broodmother|queen|'
                              r'captain|sergeant|praetor|phase-smith|phase smith)[\s\d]*$', re.I)
_FACTION_SKINS = (('_Purifier_', 'purifier'), ('_Taldarim_', 'taldarim'), ('_Primal_', 'primal'))
_SKIN_TOKENS = ('_CovertOps_', '_Junker_', '_Aquatic_', '_Webby_', '_AmonBrood_', '_CollectorEdition_',
                '_Collection_', '_PremiumSkin_', '_Blizzcon17_')

def portrait_races():
    """Unit -> {'race': ..., 'faction': ...} for stock portraits (data/portrait_race.json, MIS-VOICE-06)."""
    global _PR
    if _PR is None: _PR = json.load(open(os.path.join(os.path.dirname(__file__), 'data', 'portrait_race.json')))['units']
    return _PR

def portrait_race(unit, parents=None):
    """Race/faction of the portrait a speaker unit shows, or None when unknown. Skin variants resolve to their
    base unit (_Purifier_/_Taldarim_/_Primal_ keep their visually distinct faction); a custom unit resolves
    through its parent chain (parents: {custom id: parent id})."""
    data = portrait_races(); u = unit or ''; seen = set()
    while u not in data and parents and u in parents and u not in seen:
        seen.add(u); u = parents[u]
    faction = None; base = u
    for _ in range(6):
        if base in data: break
        hit = False
        for tok, fac in _FACTION_SKINS:
            if tok in base: faction = fac; base = base.replace(tok, '_'); hit = True
        for tok in _SKIN_TOKENS:
            if tok in base: base = base.replace(tok, '_'); hit = True
        base = re.sub(r'_PremiumSkin_\w+_', '_', base)
        if base.endswith('_'): base = base.rstrip('_'); hit = True
        for suf, fac in (('Purifier', 'purifier'), ('Taldarim', 'taldarim')):
            if base.endswith(suf) and base[:-len(suf)] in data:
                faction = fac; base = base[:-len(suf)]; hit = True
        for suf in ('MP', 'CE'):
            if base.endswith(suf) and base[:-len(suf)] in data: base = base[:-len(suf)]; hit = True
        if not hit: break
    if base not in data: return None
    out = dict(data[base])
    if faction: out['faction'] = faction
    return out

def speaker_race_problems(unit, race, faction, parents=None):
    """Portrait race/faction vs the character's declared race/faction (MIS-VOICE-06)."""
    if race not in SPEAKER_RACES:
        return ['race must be one of %s (got %r)' % ('/'.join(SPEAKER_RACES), race)]
    pr = portrait_race(unit, parents)
    if pr is None:
        return ['portrait %s has no known race (data/portrait_race.json): pick a portrait whose race is known, '
                'or add the unit there with an unambiguous race' % unit]
    out = []
    if pr['race'] != race:
        out.append('portrait %s is %s, the character is %s: the player sees the wrong race - pick a %s portrait '
                   'unit (or declare a story reason with SPEAKER_PORTRAIT_OK)' % (unit, pr['race'], race, race))
    pf = pr.get('faction')
    if pf and (faction or '-').lower() != pf:
        out.append('portrait %s reads as %s, the character is declared faction=%s: declare faction=%s or pick a '
                   'portrait that does not carry that faction look' % (unit, pf, faction or '-', pf))
    return out

def parse_speakers_brief(text):
    """Brief SPEAKERS registry lines -> ({name: fields}, {name: exception reason}, [parse problems]).
    Format, one line per speaker:
      SPEAKERS: <name> :: race=<race> :: faction=<faction or -> :: importance=<major|recurring|minor> ::
                portrait=<unit type> :: intro=<dialogue:<line id>|visual:<beat>|objective:<beat>|
                briefing:<beat>|previous:<where introduced>|none>
    Deliberate portrait/race mismatch (disguise, possession, stolen voice):
      SPEAKER_PORTRAIT_OK: <name> :: <story reason, 25+ characters>"""
    reg, exc, probs = {}, {}, []
    for line in (text or '').splitlines():
        m = re.match(r'^SPEAKERS:\s*(.+)$', line.strip())
        if m:
            parts = [p.strip() for p in m.group(1).split('::')]
            name = parts[0]; fields = {}
            for p in parts[1:]:
                if '=' not in p: probs.append('SPEAKERS line for %r: %r is not key=value' % (name, p)); continue
                k, v = p.split('=', 1); fields[k.strip().lower()] = v.strip()
            if name in reg: probs.append('SPEAKERS registry declares %r twice' % name)
            reg[name] = fields; continue
        m = re.match(r'^SPEAKER_PORTRAIT_OK:\s*(.+?)\s*::\s*(.+)$', line.strip())
        if m: exc[m.group(1).strip()] = m.group(2).strip()
    return reg, exc, probs

def _intro_problems(name, importance, intro, lines, own_first, race='', declared=None):
    """Introduction beat of a major/recurring speaker (MIS-VOICE-06); minor extras are exempt."""
    if importance == 'minor':
        return [] if intro in (None, '', 'none') or ':' in (intro or '') else \
            ['%s: intro=%r is not dialogue:<line id>, visual/objective/briefing/previous:<beat> or none' % (name, intro)]
    if not intro or intro == 'none':
        return ['%s is %s but has no introduction beat: declare intro=dialogue:<line id> (a line at or before '
                'their first line that names them, their own self-introduction included), intro=visual/objective/'
                'briefing:<beat>, or intro=previous:<where an earlier chapter introduced them>' % (name, importance)]
    kind, _, rest = intro.partition(':'); kind = kind.strip().lower(); rest = rest.strip()
    if kind == 'dialogue':
        by_id = {}
        for i, l in enumerate(lines):
            by_id[l.get('id')] = (i, l); by_id[re.sub(r'^VSF_', '', l.get('id') or '')] = (i, l)
        if rest not in by_id:
            return ['%s: intro line %r does not exist in the manifest lines' % (name, rest)]
        i, l = by_id[rest]
        tokens = [w for w in re.findall(r"[A-Za-z][A-Za-z'-]+", name) if len(w) >= 3]
        named = tokens and re.search(r'\b%s\b' % re.escape(tokens[-1]), l.get('text') or '', re.I)
        if not named:
            return ['%s: intro line %s does not name them (no %r in its text): another speaker introduces them, '
                    'they introduce themselves, or declare a visual/objective/briefing beat instead'
                    % (name, rest, tokens[-1] if tokens else name)]
        # Coherence: a formal introduction by a speaker of another race/faction reads
        # incoherent (a Protoss introducing a Zerg queen). Self-introduction, own-side
        # naming, or a visual/objective/briefing beat fit instead.
        introducer = l.get('speaker')
        if introducer and introducer != name and declared:
            irace = ((declared.get(introducer) or {}).get('race') or '').lower()
            if race and irace and irace != race:
                return ['%s: intro line %s has %s (%s) formally introducing %s (%s): introductions must '
                        'fit faction, relationship and story - let them introduce themselves, be named '
                        'by their own side, or use a visual/objective/briefing beat'
                        % (name, rest, introducer, irace, name, race)]
        if own_first is not None and i > own_first:
            return ['%s: intro line %s comes after their first line %s: introduce them at or before they first '
                    'speak' % (name, rest, lines[own_first].get('id'))]
        return []
    if kind in ('visual', 'objective', 'briefing', 'previous'):
        need = 15 if kind == 'previous' else 25
        if len(rest) < need:
            return ['%s: intro=%s:<beat> needs a concrete beat of %d+ characters (got %r)' % (name, kind, need, rest)]
        return []
    return ['%s: intro=%r is not dialogue:<line id>, visual/objective/briefing/previous:<beat> or none' % (name, intro)]

def speaker_registry_problems(manifest, brief_text):
    """Every dialogue speaker is registered and introduced, portrait race/faction fits (MIS-VOICE-06).
    manifest: the map manifest (speakers from MapProject.speaker, lines from MapProject.say).
    brief_text: Design_Brief.md text, or None when no brief sits beside the map (examples); with a brief,
    its SPEAKERS registry must agree with the build script's speaker() declarations."""
    lines = manifest.get('lines') or []
    declared = {s.get('name'): s for s in manifest.get('speakers') or []}
    if not lines and not declared: return []
    out = []
    reg, exc, probs = ({}, {}, []) if brief_text is None else parse_speakers_brief(brief_text)
    out += probs
    if brief_text is not None and lines and not reg:
        out.append('Design_Brief.md has no SPEAKERS registry: one "SPEAKERS: <name> :: race=<race> :: '
                   'faction=<faction or -> :: importance=<major|recurring|minor> :: portrait=<unit type> :: '
                   'intro=<beat>" line per dialogue speaker (MIS-VOICE-06)')
    parents = {m.get('id'): m.get('parent') for m in manifest.get('custom') or [] if m.get('kind') == 'unit'}
    counts = {}; first = {}
    for i, l in enumerate(lines):
        counts[l.get('speaker')] = counts.get(l.get('speaker'), 0) + 1
        first.setdefault(l.get('speaker'), i)
        if l.get('speaker') not in declared:
            out.append('line %s: speaker %r was never declared with MapProject.speaker(name, unit, voice, '
                       'gender, race=, faction=, importance=, intro=)' % (l.get('id'), l.get('speaker')))
    for name in sorted(set(declared) | set(reg), key=lambda n: n or ''):
        s = declared.get(name) or {}; b = reg.get(name)
        if brief_text is not None and reg and name not in reg:
            out.append('speaker %r speaks but is missing from the brief SPEAKERS registry' % name)
        if brief_text is not None and name in reg and name not in declared:
            out.append('brief SPEAKERS registry declares %r, but the build script never declares them with '
                       'MapProject.speaker()' % name)
        if not name or _GENERIC_SPEAKER.match(name):
            out.append('speaker name %r is generic: the subtitle name must identify the character (title + '
                       'proper name), not a role or unit type' % (name,))
        n = counts.get(name, 0)
        if name in declared and n == 0:
            out.append('speaker %r is declared but never speaks: remove the stale registry entry or give them '
                       'their lines' % name)
        # one source of truth per field; brief and build script must agree where both declare it
        fields = {}
        for key, mkey in (('race', 'race'), ('faction', 'faction'), ('importance', 'importance'),
                          ('portrait', 'unit'), ('intro', 'intro'), ('gender', 'gender'), ('voice', 'voice'),
                          ('age', 'age'), ('role', 'role'), ('fx', 'fx')):
            mv = s.get(mkey); bv = (b or {}).get(key)
            if mv is not None: mv = str(mv).strip()
            if key == 'faction': mv = mv or '-'; bv = bv or '-'
            agree = bv == mv or (key == 'intro' and bv and mv and bv.split(':')[0] == mv.split(':')[0])
            if brief_text is not None and b is not None and bv is not None and mv is not None and not agree:
                out.append('%s: brief SPEAKERS says %s=%s, MapProject.speaker() declares %s=%s: registry and '
                           'build script must agree' % (name, key, bv, key, mv))
            fields[key] = mv if mv is not None else bv
            if fields[key] is None and name in declared and not (key in ('age','role','fx') and (s.get('importance') or '').lower()=='minor'):
                out.append('%s: no %s declared: MapProject.speaker(..., %s=...) and the brief SPEAKERS line '
                           'must both carry it (MIS-VOICE-06)' % (name, key, key))
        race = (fields.get('race') or '').lower(); faction = (fields.get('faction') or '-').lower()
        importance = (fields.get('importance') or '').lower(); portrait = fields.get('portrait')
        if importance and importance not in SPEAKER_IMPORTANCE:
            out.append('%s: importance must be major, recurring or minor (got %r)' % (name, importance))
        if importance == 'minor' and n > 2:
            out.append('%s is declared minor but speaks %d lines: minor extras get 1-2 lines; a speaker with '
                       'more is recurring and needs an introduction beat' % (name, n))
        units = sorted({l.get('unit') for l in lines if l.get('speaker') == name})
        if len(units) > 1:
            out.append('%s speaks through several portraits %s: one character, one portrait, or declare the '
                       'story reason with SPEAKER_PORTRAIT_OK' % (name, units))
        elif units and portrait and units[0] != portrait:
            out.append('%s: lines use portrait %s, the registry declares portrait=%s' % (name, units[0], portrait))
        # deliberate mismatch: story reason in the brief and in speaker(), specific to this speaker
        reason_b = exc.get(name); reason_m = (s.get('portrait_exception') or '').strip()
        exception = bool(reason_m and len(reason_m) >= 25 and (brief_text is None or (reason_b and len(reason_b) >= 25)))
        if (reason_b or reason_m) and not exception:
            out.append('%s: SPEAKER_PORTRAIT_OK needs a story reason of 25+ characters in the brief '
                       '("SPEAKER_PORTRAIT_OK: %s :: <reason>") and portrait_exception= in MapProject.speaker()'
                       % (name, name))
        if portrait and race:
            probs2 = speaker_race_problems(portrait, race, faction, parents)
            if exception:
                probs2 = [p for p in probs2 if 'has no known race' in p or 'race must be' in p]
            out += ['%s: %s' % (name, p) for p in probs2]
        if name in declared and brief_text is not None and importance in ('major','recurring'):
            out += ['%s: %s' % (name, p) for p in voice_fit_problems(race, (fields.get('age') or '').lower(), fields.get('role'), (fields.get('fx') or '').lower())]
            out += ['%s: %s' % (name, p) for p in speaker_problems(portrait, fields.get('voice'), (fields.get('gender') or '').lower())] if portrait and fields.get('voice') else []
        if importance in SPEAKER_IMPORTANCE:
            out += _intro_problems(name, importance, fields.get('intro'), lines, first.get(name), race, declared)
    for name in exc:
        if name not in declared and name not in reg:
            out.append('SPEAKER_PORTRAIT_OK names %r, who is not a declared speaker: exemptions belong to a '
                       'specific speaker of this map' % name)
    return out

def rescue_code(name, player, x, y, trigger_r, hostile, siege, trigger_player):
    n = re.sub(r'\W', '', name)
    alli = ''.join('    PlayerSetAlliance(%d, c_allianceIdPassive, %d, true); PlayerSetAlliance(%d, c_allianceIdPassive, %d, true);\n' % (h, player, player, h) for h in hostile)
    open_ = ''.join('    PlayerSetAlliance(%d, c_allianceIdPassive, %d, false); PlayerSetAlliance(%d, c_allianceIdPassive, %d, false);\n' % (s, player, player, s) for s in siege)
    code = ('bool vsf_rescueOpen_%(n)s = false;\n'
            'bool vsf_RescueWatch_%(n)s (bool testConds, bool runActions) {\n'
            '    if (vsf_rescueOpen_%(n)s) { return true; }\n'
            '    if (UnitGroupCount(UnitGroup(null, %(tp)d, RegionCircle(Point(%(x).1f, %(y).1f), %(r).1f), UnitFilter(0, 0, 0, (1 << (c_targetFilterDead - 32))), 0), c_unitCountAlive) == 0) { return true; }\n'
            '    vsf_rescueOpen_%(n)s = true;   // the player is here: the siege begins (MIS-RESCUE-01)\n%(open)s'
            '    return true;\n}\n'
            'void vsf_RescueInit_%(n)s () {\n    // %(name)s: every enemy holds fire on player %(p)d until the player arrives (MIS-RESCUE-01)\n%(alli)s'
            '    TriggerAddEventTimePeriodic(TriggerCreate("vsf_RescueWatch_%(n)s"), 1.0, c_timeGame);\n}\n') % dict(
        n=n, tp=trigger_player, x=x, y=y, r=trigger_r, open=open_, name=name, p=player, alli=alli)
    return code, 'vsf_RescueInit_%s();' % n

def runs(mask):
    """Boolean [y, x] mask -> [[y, x0, x1], ...] row runs (x1 exclusive), compact for the manifest."""
    out = []
    for y in range(mask.shape[0]):
        row = np.flatnonzero(np.diff(np.concatenate([[0], mask[y].astype(np.int8), [0]])))
        out += [[y, int(a), int(b)] for a, b in zip(row[::2], row[1::2])]
    return out

def unruns(rr, shape):
    m = np.zeros(shape, bool)
    for y, a, b in rr: m[y, a:b] = True
    return m

def sc2_plateau_area(walk, cl, src_mask, level):
    from scipy import ndimage as ndi
    sl, _ = ndi.label(walk & (cl == level)); ids = set(np.unique(sl[ndi.binary_dilation(src_mask, iterations=2)]).tolist()) - {0}
    m = np.isin(sl, list(ids)); return int(m.sum()), m

def sc2_disc_area(walk, x, y, r):
    H, W = walk.shape; yy, xx = np.mgrid[0:H, 0:W]
    return int((walk & (((xx + 0.5 - x) ** 2 + (yy + 0.5 - y) ** 2) <= r * r)).sum())
