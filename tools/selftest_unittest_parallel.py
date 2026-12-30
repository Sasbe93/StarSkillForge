#!/usr/bin/env python3
"""Selftest for GEN-TEST-10: parallel isolated cells in unit test maps."""
import os, subprocess, sys, tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path[:0] = [os.path.join(ROOT, 'tools', 'checks'), os.path.join(ROOT, 'tools', 'lib')]
import checks_unittest_parallel as P


GOOD_MULTI_TRIGGER = """const int CELLS = 6;
region[CELLS] cellReg;
bool[CELLS] cellBusy;
int[CELLS] cellStep;
bank results;

void ClearCell (int c) {
    unitgroup g = UnitGroup(null, c_playerAny, cellReg[c], UnitFilter(0, 0, 0, 0), 0);
    UnitGroupLoopBegin(g);
    while (!UnitGroupLoopDone()) {
        UnitRemove(UnitGroupLoopCurrent());
        UnitGroupLoopStep();
    }
    UnitGroupLoopEnd();
}

void RunCell (int c) {
    if (!cellBusy[c]) {
        cellBusy[c] = true;
        cellStep[c] += 1;
        BankValueSetFromString(results, "Results", "C" + IntToString(c), "[PASS] ok");
        ClearCell(c);
        cellBusy[c] = false;
    }
}

bool OnCell0 (bool a, bool b) { RunCell(0); return true; }
bool OnCell1 (bool a, bool b) { RunCell(1); return true; }
bool OnCell2 (bool a, bool b) { RunCell(2); return true; }
bool OnCell3 (bool a, bool b) { RunCell(3); return true; }
bool OnCell4 (bool a, bool b) { RunCell(4); return true; }
bool OnCell5 (bool a, bool b) { RunCell(5); return true; }

void InitUnitTest () {
    int c; trigger tr;
    results = BankLoad("UnitTest", 1);
    VisRevealerCreate(1, RegionEntireMap());
    for (c = 0; c < CELLS; c += 1) {
        cellReg[c] = RegionRect(8.0 + 40.0 * IntToFixed(c), 8.0, 44.0 + 40.0 * IntToFixed(c), 100.0);
    }
    tr = TriggerCreate("OnCell0"); TriggerAddEventTimePeriodic(tr, 0.25, c_timeGame);
    tr = TriggerCreate("OnCell1"); TriggerAddEventTimePeriodic(tr, 0.25, c_timeGame);
    tr = TriggerCreate("OnCell2"); TriggerAddEventTimePeriodic(tr, 0.25, c_timeGame);
    tr = TriggerCreate("OnCell3"); TriggerAddEventTimePeriodic(tr, 0.25, c_timeGame);
    tr = TriggerCreate("OnCell4"); TriggerAddEventTimePeriodic(tr, 0.25, c_timeGame);
    tr = TriggerCreate("OnCell5"); TriggerAddEventTimePeriodic(tr, 0.25, c_timeGame);
}
"""

GOOD_LOOP_SCHEDULER = """const int LANES = 6;
region[LANES] laneReg;
int[LANES] laneStep;
bank results;

void TickLane (int c) {
    int n = UnitGroupCount(UnitGroup("Marine", 1, laneReg[c], UnitFilter(0, 0, 0, 0), 0), c_unitCountAlive);
    if (n >= 0) {
        BankValueSetFromString(results, "Results", "L" + IntToString(c), "[PASS] ok");
    }
}

bool OnTick (bool a, bool b) {
    int c;
    for (c = 0; c < LANES; c += 1) {
        TickLane(c);
    }
    return true;
}

void InitUnitTest () {
    int c; trigger tr;
    results = BankLoad("UnitTest", 1);
    for (c = 0; c < LANES; c += 1) {
        laneReg[c] = RegionRect(8.0 + 30.0 * IntToFixed(c), 8.0, 36.0 + 30.0 * IntToFixed(c), 80.0);
    }
    tr = TriggerCreate("OnTick"); TriggerAddEventTimePeriodic(tr, 0.25, c_timeGame);
}
"""

BAD_SERIAL = """int curStep = 0;
bank results;

bool OnStep (bool a, bool b) {
    curStep += 1;
    BankValueSetFromString(results, "Results", "S" + IntToString(curStep), "[PASS] ok");
    BankValueSetFromString(results, "Results", "F", "[FAIL] bad");
    return true;
}

void InitUnitTest () {
    trigger tr;
    results = BankLoad("UnitTest", 1);
    tr = TriggerCreate("OnStep"); TriggerAddEventTimePeriodic(tr, 0.25, c_timeGame);
}
"""

BAD_ENTIRE_MAP_CLEAR = GOOD_MULTI_TRIGGER.replace(
    'UnitGroup(null, c_playerAny, cellReg[c], UnitFilter(0, 0, 0, 0), 0)',
    'UnitGroup(null, c_playerAny, RegionEntireMap(), UnitFilter(0, 0, 0, 0), 0)',
)

BAD_NO_REGIONS = GOOD_MULTI_TRIGGER.replace(
    'cellReg[c] = RegionRect(8.0 + 40.0 * IntToFixed(c), 8.0, 44.0 + 40.0 * IntToFixed(c), 100.0);',
    '// no per-cell region defined',
)


def _files(code):
    return {'MapScript.galaxy': code.encode('utf-8')}


def mutations(c, sub, rewrite):
    def inject():
        with open(os.path.join(c, 'MapScript.galaxy'), 'a', encoding='utf-8') as f:
            f.write('\n' + BAD_SERIAL)

    return {
        'unit test runs checks serially on one step counter': ('unittest_parallel', inject),
    }


def run_tests(ok):
    rows = P.check_files(_files(GOOD_MULTI_TRIGGER))
    ok(all(s == 'PASS' for s, _ in rows), 'GEN-TEST-10 accepts 6-cell multi-trigger parallel unit test')

    rows = P.check_files(_files(GOOD_LOOP_SCHEDULER))
    ok(all(s == 'PASS' for s, _ in rows), 'GEN-TEST-10 accepts 6-lane loop-based parallel unit test')

    rows = P.check_files(_files(BAD_SERIAL))
    ok(any(s == 'FAIL' and 'serial scheduler' in m for s, m in rows), 'GEN-TEST-10 rejects serial single-step scheduler')

    rows = P.check_files(_files(BAD_ENTIRE_MAP_CLEAR))
    ok(any(s == 'FAIL' and 'RegionEntireMap' in m for s, m in rows), 'GEN-TEST-10 rejects RegionEntireMap unit scans in parallel cells')

    rows = P.check_files(_files(BAD_NO_REGIONS))
    ok(any(s == 'FAIL' and 'no per-cell regions' in m for s, m in rows), 'GEN-TEST-10 rejects parallel cells without per-cell regions')

    # CLI exit codes: 0 pass, 1 fail, 2 unreadable
    cmd = [sys.executable, os.path.join(ROOT, 'tools', 'checks', 'checks_unittest_parallel.py')]
    with tempfile.TemporaryDirectory() as tmp:
        good_p = os.path.join(tmp, 'good.galaxy')
        bad_p = os.path.join(tmp, 'bad.galaxy')
        open(good_p, 'w', encoding='utf-8').write(GOOD_MULTI_TRIGGER)
        open(bad_p, 'w', encoding='utf-8').write(BAD_SERIAL)
        r0 = subprocess.run(cmd + [good_p], capture_output=True, text=True).returncode
        r1 = subprocess.run(cmd + [bad_p], capture_output=True, text=True).returncode
        r2 = subprocess.run(cmd + [os.path.join(tmp, 'missing.galaxy')], capture_output=True, text=True).returncode
        ok((r0, r1, r2) == (0, 1, 2), 'GEN-TEST-10 CLI exit codes: pass 0, fail 1, missing 2 (%r)' % ((r0, r1, r2),))


def main():
    failed = 0
    def ok(cond, msg):
        nonlocal failed
        print(('%s %s' % ('PASS' if cond else 'FAIL', msg)))
        if not cond:
            failed += 1
    run_tests(ok)
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
