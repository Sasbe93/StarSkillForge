"""Mission safety and remake fidelity helpers (playtest feedback, The Long Dusk SC2 playtest).

- Speakers (MIS-VOICE-04): every speaker declares a gender; the portrait unit and the TTS voice must match it.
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
