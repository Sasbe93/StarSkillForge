"""Selftest for GEN-AI-26: custom AI attack cycles that must not stall."""
import os, sys, tempfile, types

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
for _p in ('tools', os.path.join('tools', 'checks'), os.path.join('tools', 'lib')):
    if os.path.join(ROOT, _p) not in sys.path: sys.path.insert(0, os.path.join(ROOT, _p))

GOOD = r'''int[16] aiWaveState;
fixed[16] aiGatherSince;
fixed[16] aiDefendSince;
point[16] aiWaveTarget;
bank aiBank;

void aiLog (string tag, string detail) {
    BankValueSetFromString(aiBank, "AI", IntToString(FixedToInt(GameGetMissionTime())), tag + detail);
}

void aiWave (int p) {
    unitgroup army = aiArmy(p);
    int own = aiStrength(army); int enemy = aiSeenEnemyStrength(p); int local = 0;
    bool superior = own * 10 >= enemy * 13;
    bool capped = PlayerGetPropertyInt(p, c_playerPropSuppliesUsed) >= PlayerGetPropertyInt(p, c_playerPropSuppliesLimit);
    bool gatherTimeout = GameGetMissionTime() >= aiGatherSince[p] + 60.0;
    bool launch = false;
    if (aiBaseThreat(p)) {
        UnitGroupIssueOrder(army, OrderTargetingPoint(AbilityCommand("attack", 0), aiThreatPoint(p)), c_orderQueueReplace);
        if (GameGetMissionTime() >= aiDefendSince[p] + 30.0) { aiReleaseDefenders(p); }
    }
    if (enemy * 10 > own * 13 && aiWaveState[p] == 1) {
        aiWaveState[p] = 0;
        aiGatherSince[p] = GameGetMissionTime();
        aiLog("AI_RETREAT", "|target=" + aiPointText(aiWaveTarget[p]) + "|ratio=" + IntToString(own) + "|why=ENEMY_STRONGER");
        return;
    }
    if (aiWaveState[p] == 1 && aiWaveTarget[p] == null) {
        aiWaveTarget[p] = aiNextKnownTarget(p);
        if (aiWaveTarget[p] == null) { aiWaveTarget[p] = aiScoutPoint(p); }
        UnitGroupIssueOrder(army, OrderTargetingPoint(AbilityCommand("attack", 0), aiWaveTarget[p]), c_orderQueueReplace);
        aiLog("RETARGET", "|target=" + aiPointText(aiWaveTarget[p]) + "|ratio=" + IntToString(own));
        return;
    }
    if (superior) { launch = true; }
    else if (capped) { launch = true; }
    else if (gatherTimeout) { launch = true; }
    if (launch && aiWaveState[p] == 0) {
        aiWaveTarget[p] = aiNextKnownTarget(p);
        if (aiWaveTarget[p] == null) { aiWaveTarget[p] = aiScoutPoint(p); }
        aiWaveState[p] = 1;
        UnitGroupIssueOrder(army, OrderTargetingPoint(AbilityCommand("attack", 0), aiWaveTarget[p]), c_orderQueueReplace);
        aiLog("WAVE_LAUNCH", "|target=" + aiPointText(aiWaveTarget[p]) + "|ratio=" + IntToString(own));
    } else {
        aiLog("AI_HOLD", "|why=WAIT_INTERVAL|target=" + aiPointText(aiWaveTarget[p]) + "|ratio=" + IntToString(own));
    }
}
'''

def change(old, new, src=None):
    s = GOOD if src is None else src
    if old not in s:
        raise AssertionError('fixture text not found: ' + old)
    return s.replace(old, new)

LOCAL = change("    if (enemy * 10 > own * 13 && aiWaveState[p] == 1) {",
    "    for (i = 1; i <= UnitGroupCount(army, c_unitCountAlive); i += 1) {\n"
    "        if (DistanceBetweenPoints(UnitGetPosition(UnitGroupUnit(army, i)), aiWaveTarget[p]) <= 22.0) { local += 1; }\n"
    "    }\n"
    "    if (enemy * 10 > local * 13 && aiWaveState[p] == 1) {")

BAD = {
 'no gather timeout': (change("else if (gatherTimeout) { launch = true; }", "else if (UnitGroupCount(army, c_unitCountAlive) >= 12) { launch = true; }"), 'timed exit from gathering'),
 'no defense limit': (change("if (GameGetMissionTime() >= aiDefendSince[p] + 30.0) { aiReleaseDefenders(p); }", "aiReleaseDefenders(0);"), 'defense without a time limit'),
 'no superiority': (change("if (superior) { launch = true; }", "if (UnitGroupCount(army, c_unitCountAlive) >= 20) { launch = true; }"), 'when the army is superior'),
 'no supply cap': (change("else if (capped) { launch = true; }", "else if (UnitGroupCount(army, c_unitCountAlive) >= 20) { launch = true; }"), 'at the supply cap'),
 'no scouting fallback': (GOOD.replace("aiScoutPoint(p)", "aiHome(p)").replace(
     'aiWaveTarget[p] = aiNextKnownTarget(p);', 'aiWaveTarget[p] = aiHome(p);').replace('RETARGET', 'UPDATE').replace('aiNextKnownTarget', 'aiHome'), 'complete retarget path'),
 'local retreat': (LOCAL, 'counts only own units near the target'),
 'no logs': (GOOD.replace('BankValueSetFromString(aiBank, "AI", IntToString(FixedToInt(GameGetMissionTime())), tag + detail);', ''), 'bank log'),
 'no ratio log': (GOOD.replace('|ratio=', '|unused=').replace('aiPointText(aiWaveTarget[p]) + "|unused=" + IntToString(own)', 'aiPointText(aiWaveTarget[p])'), 'strength ratio'),
}


def context(src, d=None):
    return types.SimpleNamespace(files={'MapScript.galaxy': src.encode()}, script=src, manifest={}, dir=d)


def mutations(c, sub, rewrite):
    def inject():
        with open(os.path.join(c, 'MapScript.galaxy'), 'a', encoding='utf-8') as f:
            f.write('\n' + LOCAL)
    return {'AI: retreat based only on units near the target': ('ai_attack_liveness', inject)}


def run_tests(ok):
    import checks_ai_liveness as C

    def fails(rows):
        return [m for s, m in rows if s == 'FAIL']

    good = C.check_map(context(GOOD))
    ok(len(good) == 1 and good[0][0] == 'PASS', 'GEN-AI-26 accepts a complete AI attack cycle: %r' % (good,))
    for name, (src, phrase) in BAD.items():
        f = fails(C.check_map(context(src)))
        ok(len(f) == 1 and phrase in f[0], 'GEN-AI-26 rejects %s with one finding: %r' % (name, f))
    commented = GOOD.replace('else if (capped) { launch = true; }', '// else if (capped) { launch = true; }')
    f = fails(C.findings(commented))
    ok(len(f) == 1 and 'at the supply cap' in f[0], 'GEN-AI-26 ignores commented-out supply launch: %r' % (f,))

    mission = 'void TriggerSea () { UnitGroupIssueOrder(army, OrderTargetingPoint(AbilityCommand("attack", 0), pt), c_orderQueueReplace); }'
    f = fails(C.findings(mission))
    ok(len(f) == 0, 'GEN-AI-26 ignores a one-off scripted attack without an AI cycle: %r' % (f,))

    # A local count used only for logging is not a retreat decision.
    logged = change("    if (enemy * 10 > own * 13 && aiWaveState[p] == 1) {",
        "    if (DistanceBetweenPoints(UnitGetPosition(UnitGroupUnit(army, 1)), aiWaveTarget[p]) <= 22.0) { local += 1; }\n"
        "    if (enemy * 10 > own * 13 && aiWaveState[p] == 1) {")
    f = fails(C.findings(logged))
    ok(len(f) == 0, 'GEN-AI-26 accepts a local count that does not decide the retreat: %r' % (f,))

    with tempfile.TemporaryDirectory() as tmp:
        note = os.path.join(tmp, 'Design_Note.md')
        for text, expected, label in [
            ('AI_ATTACK_LIVENESS_OK: aiWave :: scripted boss compares only guards at the gate\n', 0, 'matching exemption'),
            ('AI_ATTACK_LIVENESS_OK: aiOther :: scripted boss compares only guards at the gate\n', 1, 'exemption for another function'),
            ('AI_ATTACK_LIVENESS_OK: aiWave ::\n', 1, 'exemption without a reason'),
        ]:
            with open(note, 'w', encoding='utf-8') as fh: fh.write(text)
            f = fails(C.check_map(context(LOCAL, tmp)))
            ok(len(f) == expected, 'GEN-AI-26 %s: %r' % (label, f))
        os.remove(note)
        other = os.path.join(tmp, 'other'); os.mkdir(other)
        with open(os.path.join(other, 'Design_Note.md'), 'w', encoding='utf-8') as fh:
            fh.write('AI_ATTACK_LIVENESS_OK: aiWave :: belongs to a different map\n')
        f = fails(C.check_map(context(LOCAL, tmp)))
        ok(len(f) == 1, 'GEN-AI-26 does not use another map\'s exemption: %r' % (f,))

        mod = os.path.join(tmp, 'Example.SC2Mod'); os.mkdir(mod)
        for src, expected in [(GOOD, 0), (LOCAL, 1)]:
            with open(os.path.join(mod, 'AI.galaxy'), 'w', encoding='utf-8') as fh: fh.write(src)
            with open(os.path.join(mod, 'AI.galaxy'), 'rb') as fh: data = fh.read()
            files = {'AI.galaxy': data}
            f = fails(C.mod_findings(files, mod))
            ok(len(f) == expected, 'GEN-AI-26 mod check expects %d failures: %r' % (expected, f))


def main():
    import checks  # noqa: F401
    failed = []
    def ok(cond, msg):
        print(('PASS ' if cond else 'FAIL ') + msg)
        if not cond: failed.append(msg)
    run_tests(ok)
    print('selftest_ai_liveness: %d FAIL' % len(failed))
    sys.exit(1 if failed else 0)

if __name__ == '__main__':
    main()
