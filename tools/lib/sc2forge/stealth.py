"""Stealth runtime (MIS-ALARM-01..03, docs/knowledge/sc2-stealth-missions.md): alarm sight loop, lure, patrols.

The alarm network is a 0.25 s loop over registered SENSORS (structures, e.g. a Watchlight: raise the alarm when a
target-player unit stays inside the radius for the trip delay) and WATCHERS (units, e.g. a Watchman: when one sees a
target unit it starts CALLING; after the call time the alarm is raised; killing it cancels). A target unit counts as
seen only when the owner has vision of its spot (VisIsVisibleForPlayer, so cliffs and cave walls block it) and, if it
is burrowed or cloaked, a registered DETECTOR of the owner stands within that detector's radius. On top, the
sensor itself must see it: a clear line over the terrain (no higher cliff, no unpathable cell between them), inside
its view cone if it has one (searchlights sweep the cone), and the unit must not be a Changeling in disguise. Blinded sensors and
lured watchers do not see. On an alarm the trigger function named by `on_alarm` runs with vsf_alPoint (where) and
vsf_alSource (index) set; the mission decides the consequence (counter, response squad, lockdown) and must tell the
player (check stealth_rules).

Lure: an ability cast (stage Cast) at a point blinds sensors within blind_radius of the point for blind_seconds and
pulls the lure player's ground units within pull_radius to the point for lure_seconds (calls pause). Patrol loops
(vsf_PatrolAdd) re-issue their route after a lure, a fight or an idle moment, so no guard stands idle.
Static proof only: plaxtony type-checks it; the timing feel needs an in-game test."""

GALAXY = r'''
// ---- Stealth runtime (sc2forge.stealth): alarm sight loop, detectors, lure, patrols ----
unit[32] vsf_alUnit;
fixed[32] vsf_alRad;
fixed[32] vsf_alDelay;
fixed[32] vsf_alProg;
bool[32] vsf_alWatcher;
fixed[32] vsf_alBlind;
fixed[32] vsf_alLured;
int[32] vsf_alTag;
bool[32] vsf_alTagOn;
int vsf_alCount = 0;
fixed[32] vsf_alCone;     // half-angle of the sensor's view cone in degrees (0 = all round)
fixed[32] vsf_alArc;      // sweep: the cone turns +-vsf_alArc around vsf_alBase (searchlight), 0 = fixed
fixed[32] vsf_alBase;
fixed[32] vsf_alSweepDir;
unit[16] vsf_detUnit;
fixed[16] vsf_detRad;
int vsf_detCount = 0;
int vsf_alTarget = 1;
string vsf_alHandler = "";
string vsf_alCallHandler = "";
point vsf_alPoint;
int vsf_alSource = 0;
bool vsf_alOn = false;
fixed vsf_alNow = 0.0;
trigger vsf_trigAlarmLoop;
unit[24] vsf_ptUnit;
point[96] vsf_ptWay;
int[24] vsf_ptN;
int[24] vsf_ptAt;
fixed[24] vsf_ptLured;
int vsf_ptCount = 0;
point vsf_lurePoint;
int vsf_lureBlinded = 0;
int vsf_lurePulled = 0;

int vsf_AlarmAddSensor (unit u, fixed radius, fixed delay) {
    if (vsf_alCount >= 32) { return -1; }
    vsf_alUnit[vsf_alCount] = u; vsf_alRad[vsf_alCount] = radius; vsf_alDelay[vsf_alCount] = delay;
    vsf_alWatcher[vsf_alCount] = false; vsf_alProg[vsf_alCount] = 0.0;
    vsf_alCount += 1;
    return vsf_alCount - 1;
}
int vsf_AlarmAddWatcher (unit u, fixed sight, fixed callTime) {
    int i = vsf_AlarmAddSensor(u, sight, callTime);
    if (i >= 0) { vsf_alWatcher[i] = true; }
    return i;
}
void vsf_AlarmAddDetector (unit u, fixed radius) {
    if (vsf_detCount >= 16) { return; }
    vsf_detUnit[vsf_detCount] = u; vsf_detRad[vsf_detCount] = radius; vsf_detCount += 1;
}
bool vsf_AlarmDetected (point p) {
    int k = 0;
    while (k < vsf_detCount) {
        if (UnitIsAlive(vsf_detUnit[k]) && DistanceBetweenPoints(UnitGetPosition(vsf_detUnit[k]), p) <= vsf_detRad[k]) { return true; }
        k += 1;
    }
    return false;
}
// Line of sight from sensor to target over the terrain (Hollin Reach v1: alarms fired on plain range through cave walls,
// and VisIsVisibleForPlayer is true when ANY unit of the owner sees the spot). Every 0.5 cells along the line: a cell
// higher than the sensor's cliff level, or unpathable ground (ice walls painted no-pathing, rocks, buildings), blocks the
// view; the first 1.5 and the last 0.75 cells are skipped (the sensor's own footprint, the target's spot).
bool vsf_AlarmLos (point a, point b) {
    fixed d = DistanceBetweenPoints(a, b);
    fixed s = 1.5;
    int lvl = CliffLevel(a);
    point p;
    while (s < d - 0.75) {
        p = PointWithOffsetPolar(a, s, AngleBetweenPoints(a, b));
        if (CliffLevel(p) > lvl || !PointPathingPassable(p)) { return false; }
        s += 0.5;
    }
    return true;
}
// A Changeling that has taken a Terran or Protoss shape (ChangelingMarine, ChangelingMarineShield, ChangelingZealot,
// ChangelingZergling...) is taken for a friend, as in the stock game: sensors ignore it. The unshaped Changeling is seen.
bool vsf_AlarmDisguised (unit t) {
    string ty = UnitGetType(t);
    return StringSub(ty, 1, 10) == "Changeling" && ty != "Changeling";
}
bool vsf_AlarmInCone (int i, point p) {
    fixed a;
    if (vsf_alCone[i] <= 0.0) { return true; }
    a = AngleBetweenPoints(UnitGetPosition(vsf_alUnit[i]), p) - UnitGetFacing(vsf_alUnit[i]);
    while (a > 180.0) { a -= 360.0; }
    while (a < -180.0) { a += 360.0; }
    return AbsF(a) <= vsf_alCone[i];
}
void vsf_AlarmSetCone (int i, fixed halfAngle, fixed arc) {
    if (i < 0) { return; }
    vsf_alCone[i] = halfAngle; vsf_alArc[i] = arc; vsf_alBase[i] = UnitGetFacing(vsf_alUnit[i]); vsf_alSweepDir[i] = 1.0;
}
void vsf_AlarmSweep (int i) {
    fixed f;
    if (vsf_alArc[i] <= 0.0 || !UnitIsAlive(vsf_alUnit[i])) { return; }
    f = UnitGetFacing(vsf_alUnit[i]) + vsf_alSweepDir[i] * 6.0;
    if (f > vsf_alBase[i] + vsf_alArc[i]) { vsf_alSweepDir[i] = -1.0; }
    if (f < vsf_alBase[i] - vsf_alArc[i]) { vsf_alSweepDir[i] = 1.0; }
    UnitSetFacing(vsf_alUnit[i], f, 0.25);
}
// The first target unit sensor i sees, or null.
unit vsf_AlarmSeen (int i) {
    unitgroup g;
    int k;
    int owner;
    unit t;
    point p;
    if (!UnitIsAlive(vsf_alUnit[i])) { return null; }
    if (vsf_alBlind[i] > vsf_alNow || vsf_alLured[i] > vsf_alNow) { return null; }
    owner = UnitGetOwner(vsf_alUnit[i]);
    g = UnitGroup(null, vsf_alTarget, RegionCircle(UnitGetPosition(vsf_alUnit[i]), vsf_alRad[i]), UnitFilter(0, 0, (1 << c_targetFilterMissile), (1 << (c_targetFilterDead - 32)) | (1 << (c_targetFilterHidden - 32))), 0);
    k = UnitGroupCount(g, c_unitCountAll);
    while (k >= 1) {
        t = UnitGroupUnit(g, k);
        k -= 1;
        p = UnitGetPosition(t);
        if (!VisIsVisibleForPlayer(owner, p)) { continue; }
        if (vsf_AlarmDisguised(t)) { continue; }
        if (!vsf_AlarmInCone(i, p)) { continue; }
        if (!vsf_AlarmLos(UnitGetPosition(vsf_alUnit[i]), p)) { continue; }
        if (UnitFilterMatch(t, owner, UnitFilter((1 << c_targetFilterBuried) | (1 << c_targetFilterCloaked), 0, 0, 0)) && !vsf_AlarmDetected(p)) { continue; }
        return t;
    }
    return null;
}
void vsf_AlarmLabel (int i, text t) {
    if (!vsf_alTagOn[i]) {
        vsf_alTag[i] = TextTagCreate(t, 20, UnitGetPosition(vsf_alUnit[i]), 2.6, true, false, PlayerGroupAll());
        TextTagAttachToUnit(vsf_alTag[i], vsf_alUnit[i], 2.6);
        vsf_alTagOn[i] = true;
    } else { TextTagSetText(vsf_alTag[i], t); }
}
void vsf_AlarmUnlabel (int i) {
    if (vsf_alTagOn[i]) { TextTagDestroy(vsf_alTag[i]); vsf_alTagOn[i] = false; }
}
void vsf_AlarmRaise (int i, point p) {
    vsf_alPoint = p;
    vsf_alSource = i;
    vsf_alProg[i] = 0.0;
    vsf_AlarmUnlabel(i);
    PingCreate(PlayerGroupAll(), "PingSimple", p, Color(100.0, 15.0, 10.0), 4.0);
    if (vsf_alHandler != "") { TriggerExecute(TriggerCreate(vsf_alHandler), true, false); }
}
bool vsf_AlarmLoop (bool testConds, bool runActions) {
    int i;
    unit t;
    while (true) {
        Wait(0.25, c_timeGame);
        if (!vsf_alOn || vsf_inCinematic) { continue; }
        vsf_alNow += 0.25;
        i = 0;
        while (i < vsf_alCount) {
            vsf_AlarmSweep(i);
            t = vsf_AlarmSeen(i);
            if (t == null) {
                if (!vsf_alWatcher[i] || !UnitIsAlive(vsf_alUnit[i])) { vsf_alProg[i] = 0.0; vsf_AlarmUnlabel(i); }
                // a watcher that lost sight keeps calling (it already saw you) until it dies or is lured
                else if (vsf_alProg[i] > 0.0 && vsf_alLured[i] <= vsf_alNow) {
                    vsf_alProg[i] += 0.25;
                    vsf_AlarmLabel(i, StringToText("Calling... " + IntToString(CeilingI(vsf_alDelay[i] - vsf_alProg[i]))));
                    if (vsf_alProg[i] >= vsf_alDelay[i]) { vsf_AlarmRaise(i, UnitGetPosition(vsf_alUnit[i])); }
                }
            } else {
                if (vsf_alProg[i] == 0.0 && vsf_alWatcher[i] && vsf_alCallHandler != "") { vsf_alSource = i; TriggerExecute(TriggerCreate(vsf_alCallHandler), true, false); }
                vsf_alProg[i] += 0.25;
                if (vsf_alWatcher[i]) { vsf_AlarmLabel(i, StringToText("Calling... " + IntToString(CeilingI(vsf_alDelay[i] - vsf_alProg[i])))); }
                if (vsf_alProg[i] >= vsf_alDelay[i]) { vsf_AlarmRaise(i, UnitGetPosition(t)); }
            }
            if (!UnitIsAlive(vsf_alUnit[i])) { vsf_AlarmUnlabel(i); }
            i += 1;
        }
    }
    return true;
}
void vsf_AlarmStart (int target, string onAlarm, string onCall) {
    vsf_alTarget = target;
    vsf_alHandler = onAlarm;
    vsf_alCallHandler = onCall;
    vsf_alOn = true;
    vsf_trigAlarmLoop = TriggerCreate("vsf_AlarmLoop");
    TriggerExecute(vsf_trigAlarmLoop, false, false);
}
void vsf_AlarmStop () {
    int i = 0;
    vsf_alOn = false;
    while (i < vsf_alCount) { vsf_AlarmUnlabel(i); i += 1; }
}
// Blind every living sensor within r of p for secs (lure, EMP-like effects); returns how many were blinded.
int vsf_AlarmBlindNear (point p, fixed r, fixed secs) {
    int i = 0;
    int n = 0;
    while (i < vsf_alCount) {
        if (!vsf_alWatcher[i] && UnitIsAlive(vsf_alUnit[i]) && DistanceBetweenPoints(UnitGetPosition(vsf_alUnit[i]), p) <= r) {
            vsf_alBlind[i] = vsf_alNow + secs;
            vsf_alProg[i] = 0.0;
            n += 1;
        }
        i += 1;
    }
    return n;
}
bool vsf_AlarmBlinded (int i) { return vsf_alBlind[i] > vsf_alNow; }

// ---- patrols ----
int vsf_PatrolAdd (unit u, point a, point b, point c, point d) {
    int i = vsf_ptCount;
    if (i >= 24) { return -1; }
    vsf_ptUnit[i] = u; vsf_ptWay[i * 4] = a; vsf_ptWay[i * 4 + 1] = b; vsf_ptWay[i * 4 + 2] = c; vsf_ptWay[i * 4 + 3] = d;
    vsf_ptN[i] = 4; vsf_ptAt[i] = 0;
    vsf_ptCount += 1;
    return i;
}
bool vsf_PatrolLoop (bool testConds, bool runActions) {
    int i;
    unit u;
    while (true) {
        Wait(1.0, c_timeGame);
        if (vsf_inCinematic) { continue; }
        i = 0;
        while (i < vsf_ptCount) {
            u = vsf_ptUnit[i];
            if (UnitIsAlive(u) && vsf_ptLured[i] <= vsf_alNow && UnitOrderCount(u) == 0) {
                if (DistanceBetweenPoints(UnitGetPosition(u), vsf_ptWay[i * 4 + vsf_ptAt[i]]) < 2.5) { vsf_ptAt[i] = (vsf_ptAt[i] + 1) % vsf_ptN[i]; }
                UnitIssueOrder(u, OrderTargetingPoint(AbilityCommand("attack", 0), vsf_ptWay[i * 4 + vsf_ptAt[i]]), c_orderQueueReplace);
            }
            i += 1;
        }
    }
    return true;
}
void vsf_PatrolStart () { TriggerExecute(TriggerCreate("vsf_PatrolLoop"), false, false); }

// ---- lure: pull ground units of player `pl` within r of p to p for secs; watchers among them stop calling ----
int vsf_LureAt (point p, int pl, fixed r, fixed secs) {
    unitgroup g = UnitGroup(null, pl, RegionCircle(p, r), UnitFilter((1 << c_targetFilterGround), 0, (1 << c_targetFilterStructure) | (1 << c_targetFilterMissile), (1 << (c_targetFilterDead - 32))), 0);
    int k = UnitGroupCount(g, c_unitCountAll);
    int n = k;
    int i;
    unit u;
    while (k >= 1) {
        u = UnitGroupUnit(g, k);
        k -= 1;
        UnitIssueOrder(u, OrderTargetingPoint(AbilityCommand("move", 0), p), c_orderQueueReplace);
        i = 0;
        while (i < vsf_alCount) { if (vsf_alUnit[i] == u) { vsf_alLured[i] = vsf_alNow + secs; vsf_alProg[i] = 0.0; vsf_AlarmUnlabel(i); } i += 1; }
        i = 0;
        while (i < vsf_ptCount) { if (vsf_ptUnit[i] == u) { vsf_ptLured[i] = vsf_alNow + secs; } i += 1; }
    }
    return n;
}
'''

def lure_code(key, ability, lure_player, pull_radius, lure_seconds, blind_radius, blind_seconds, on_lure=None):
    """Trigger code for a lure ability: on the Cast stage of `ability` (any caster), vsf_lurePoint = target point,
    sensors within blind_radius are blinded for blind_seconds, lure_player's ground units within pull_radius walk to the
    point for lure_seconds. on_lure: optional galaxy statements run afterwards (e.g. the first-use line)."""
    return ('''trigger vsf_trigLure_%(k)s;
bool vsf_Lure_%(k)s (bool testConds, bool runActions) {
    vsf_lurePoint = EventUnitTargetPoint();
    vsf_lureBlinded = vsf_AlarmBlindNear(vsf_lurePoint, %(br).2f, %(bs)s);
    vsf_lurePulled = vsf_LureAt(vsf_lurePoint, %(pl)d, %(pr).2f, %(ls)s);
    %(extra)s
    return true;
}
void vsf_LureInit_%(k)s () {
    vsf_trigLure_%(k)s = TriggerCreate("vsf_Lure_%(k)s");
    TriggerAddEventUnitAbility(vsf_trigLure_%(k)s, null, AbilityCommand("%(ab)s", 0), c_abilEffectStageCast, false);
}
''' % dict(k=key, ab=ability, pl=lure_player, pr=pull_radius, ls=lure_seconds, br=blind_radius, bs=blind_seconds, extra=on_lure or '// no extra'))
