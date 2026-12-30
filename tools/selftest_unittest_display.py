#!/usr/bin/env python3
"""Selftest for GEN-TEST-09: readable, compact on-screen output of unit test maps."""
import contextlib, io, os, subprocess, sys, tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path[:0] = [os.path.join(ROOT, 'tools', 'checks'), os.path.join(ROOT, 'tools', 'lib')]
import checks_unittest_display as D


HEADER = """int summaryDlg;
int resultDlg;
int summaryLabel;
int resultLabel;
int failLabel;
bank results;
string logText;
string history;
"""

SETUP = """void BuildDisplay () {
    summaryDlg = DialogCreate(700, 60, c_anchorTop, 0, 10, false);
    DialogSetTitle(summaryDlg, StringToText("Unit test | PASS 0 / FAIL 0"));
    resultDlg = DialogCreate(700, 300, c_anchorTop, 0, 86, false);
    resultLabel = DialogControlCreate(resultDlg, c_triggerControlTypeLabel);
    DialogControlSetSize(resultLabel, PlayerGroupAll(), 660, 220);
    DialogControlSetPosition(resultLabel, PlayerGroupAll(), c_anchorTopLeft, 20, 16);
    failLabel = DialogControlCreate(resultDlg, c_triggerControlTypeLabel);
    DialogControlSetSize(failLabel, PlayerGroupAll(), 660, 30);
    DialogControlSetPosition(failLabel, PlayerGroupAll(), c_anchorTopLeft, 20, 250);
}
"""


def harness(extra='', setup=SETUP, failure='', header=''):
    return HEADER + header + setup + """void Record (string id, bool ok, string expected, string measured) {
    string full;
    string compact;
    full = id + " expected=" + expected + " measured=" + measured;
    BankValueSetFromString(results, "Results", id, full);
    compact = id + " PASS";
    if (!ok) {
        compact = id + " FAIL";
    }
    DialogControlSetPropertyAsText(resultLabel, c_triggerControlPropertyText, PlayerGroupAll(), StringToText(compact));
    DialogSetTitle(summaryDlg, StringToText("Unit test | PASS " + IntToString(1) + " / FAIL " + IntToString(0)));
""" + extra + """
    if (!ok) {
        DialogControlSetPropertyAsText(failLabel, c_triggerControlPropertyText, PlayerGroupAll(), StringToText("Check failed; see bank"));
""" + failure + """
    }
}
void StartDisplay () {
    results = BankLoad("UnitTest", 1);
    BuildDisplay();
    UIDisplayMessage(PlayerGroupAll(), c_messageAreaChat, StringToText("Commands: -help | -status | -pause"));
}
"""


def files(code):
    return {'MapScript.galaxy': code.encode('utf8')}


def mutations(c, sub, rewrite):
    bad = harness(
        extra='    UIDisplayMessage(PlayerGroupAll(), c_messageAreaDebug, StringToText(full));',
        setup=SETUP.replace('700, 300, c_anchorTop, 0, 86', '700, 300, c_anchorTop, 0, 20'))

    def inject():
        with open(os.path.join(c, 'MapScript.galaxy'), 'a', encoding='utf-8') as f:
            f.write(chr(10) + bad)

    return {
        'unit test display overlaps and prints per-check details': ('unittest_display', inject),
    }


def run_tests(ok):
    def case(name, code, needles=(), mod=None):
        rows = D.check_files(files(code), mod=mod)
        failures = [m for s, m in rows if s == 'FAIL']
        good = len(failures) == len(needles) and all(any(n in m for m in failures) for n in needles)
        if not needles:
            good = good and len(rows) == 1 and rows[0][0] == 'PASS'
        ok(good, 'GEN-TEST-09 %s%s' % (name, '' if good else ' -> %r' % (rows,)))

    case('separate summary and compact result panels pass', harness())
    case('panels touching without overlapping pass',
         harness(setup=SETUP.replace('700, 300, c_anchorTop, 0, 86', '700, 300, c_anchorTop, 0, 70')))
    case('dialogs overlapping by one pixel fail',
         harness(setup=SETUP.replace('700, 300, c_anchorTop, 0, 86', '700, 300, c_anchorTop, 0, 69')),
         ['dialog overlaps the dialog'])
    case('dialogs at exactly the same position fail',
         harness(setup=SETUP.replace('700, 300, c_anchorTop, 0, 86', '700, 300, c_anchorTop, 0, 10')),
         ['dialog overlaps the dialog'])
    case('different anchors that overlap fail',
         harness(setup=SETUP.replace('700, 300, c_anchorTop, 0, 86', '700, 300, c_anchorTopLeft, 700, 20')),
         ['dialog overlaps the dialog'])
    case('side-by-side dialogs with different anchors pass',
         harness(setup=SETUP.replace('700, 300, c_anchorTop, 0, 86', '700, 300, c_anchorBottom, 0, 0')))
    constants = SETUP.replace('700, 300, c_anchorTop, 0, 86', '700, 300, c_anchorTop, 0, TOP + 20')
    case('constant arithmetic is resolved for overlapping dialogs',
         harness(setup=constants, header='const int TOP = 30;\n'), ['dialog overlaps the dialog'])
    case('display comments do not create overlaps',
         harness(extra='    // DialogCreate(700, 60, c_anchorTop, 0, 10, false);\n'
                       '    /* UIDisplayMessage(PlayerGroupAll(), c_messageAreaDebug, StringToText("[PASS] U01")); */'))
    moved = SETUP.replace('resultDlg = DialogCreate(700, 300, c_anchorTop, 0, 86, false);',
                          'DialogCreate(1, 1, c_anchorCenter, 0, 0, false);\n'
                          '    resultDlg = DialogLastCreated();\n'
                          '    DialogSetSize(resultDlg, 700, 300);\n'
                          '    DialogSetPosition(resultDlg, c_anchorTop, 0, 86);')
    case('last-created dialog moved to a separate area passes', harness(setup=moved))
    case('last-created dialog moved onto the summary fails',
         harness(setup=moved.replace('DialogSetPosition(resultDlg, c_anchorTop, 0, 86)',
                                     'DialogSetPosition(resultDlg, c_anchorTop, 0, 20)')),
         ['dialog overlaps the dialog'])
    case('overlapping labels in one dialog fail',
         harness(setup=SETUP.replace('c_anchorTopLeft, 20, 250', 'c_anchorTopLeft, 20, 100')),
         ['label overlaps the label'])
    titled = SETUP.replace('    resultLabel = DialogControlCreate', 
                           '    DialogSetTitle(resultDlg, StringToText("Results"));\n    resultLabel = DialogControlCreate')
    case('label under the built-in dialog title fails', harness(setup=titled),
         ['area reserved for the title'])
    case('separate labels with reserved title space pass',
         harness(setup=SETUP.replace('c_anchorTopLeft, 20, 16', 'c_anchorTopLeft, 20, 48')
                 .replace('660, 220', '660, 180')
                 .replace('    resultLabel = DialogControlCreate',
                          '    DialogSetTitle(resultDlg, StringToText("Results"));\n    resultLabel = DialogControlCreate')))
    case('label extending outside its dialog fails',
         harness(setup=SETUP.replace('660, 30', '660, 80')), ['extends outside its dialog'])
    case('per-check message through a variable fails',
         harness(extra='    UIDisplayMessage(PlayerGroupAll(), c_messageAreaChat, StringToText(compact));'),
         ['sends per-check results'])
    case('colored per-check failure message fails',
         harness(extra='    UIDisplayMessage(PlayerGroupAll(), c_messageAreaChat, StringToText("<c val=\\"ff0000\\">[FAIL]</c> U01"));'),
         ['sends per-check results'])
    case('short startup and final summary messages pass',
         harness(extra='    UIDisplayMessage(PlayerGroupAll(), c_messageAreaChat, StringToText("Finished: PASS 3 / FAIL 0"));'))
    case('debug message overlapping an upper panel fails',
         harness(extra='    UIDisplayMessage(PlayerGroupAll(), c_messageAreaDebug, StringToText("Arena ready"));'),
         ['can cover messages', 'can cover messages'])
    case('full measurements displayed for every result fail',
         harness(extra='    DialogControlSetPropertyAsText(resultLabel, c_triggerControlPropertyText, PlayerGroupAll(), StringToText(full));'),
         ['displays full expected and measured values'])
    case('one short failure detail passes',
         harness(failure='        DialogControlSetPropertyAsText(failLabel, c_triggerControlPropertyText, PlayerGroupAll(), StringToText("expected=1 measured=0"));'))
    case('bank-only full details and long text pass',
         harness(extra='    logText = "[PASS] U01 ' + 'long bank detail ' * 10 + '";\n'
                       '    BankValueSetFromString(results, "Results", "extra", logText);'))
    case('100-character line passes',
         harness(extra='    DialogControlSetPropertyAsText(resultLabel, c_triggerControlPropertyText, PlayerGroupAll(), StringToText("' + 'a' * 100 + '"));'))
    case('101-character line fails',
         harness(extra='    DialogControlSetPropertyAsText(resultLabel, c_triggerControlPropertyText, PlayerGroupAll(), StringToText("' + 'a' * 101 + '"));'),
         ['longer than 100 characters'])
    case('wrapped lines pass',
         harness(extra='    DialogControlSetPropertyAsText(resultLabel, c_triggerControlPropertyText, PlayerGroupAll(), StringToText("' + 'a' * 60 + '\\n' + 'b' * 60 + '"));'))
    case('color markup does not count toward line length',
         harness(extra='    DialogControlSetPropertyAsText(resultLabel, c_triggerControlPropertyText, PlayerGroupAll(), StringToText("<c val=\\"ffffff\\">' + 'a' * 100 + '</c>"));'))
    case('unbounded accumulated result list fails',
         harness(extra='    history = history + compact;\n'
                       '    DialogControlSetPropertyAsText(resultLabel, c_triggerControlPropertyText, PlayerGroupAll(), StringToText(history));'),
         ['keeps accumulating results'])
    case('rebuilt bounded page passes',
         harness(extra='    history = "";\n'
                       '    history = history + compact;\n'
                       '    DialogControlSetPropertyAsText(resultLabel, c_triggerControlPropertyText, PlayerGroupAll(), StringToText(history));'))

    helper = """void Send (string value) {
    UIDisplayMessage(PlayerGroupAll(), c_messageAreaChat, StringToText(value));
}
"""
    case('per-check result passed to a message helper fails',
         helper + harness(extra='    Send(compact);'), ['sends per-check results'])
    case('short help passed to a message helper passes',
         helper + harness(extra='    Send("Type -help for commands");'))

    board = """int boardA;
int boardB;
void Boards () {
    color white;
    boardA = BoardCreate(2, 10, StringToText("Results"), white);
    boardB = BoardCreate(1, 1, StringToText("Summary"), white);
    BoardSetAnchor(boardA, c_anchorRight, -20, 100);
    BoardSetAnchor(boardB, c_anchorRight, -20, 20);
}
"""
    case('separate boards pass', board + harness(extra="    Boards();"))
    case('boards at the same position fail',
         board.replace('c_anchorRight, -20, 100', 'c_anchorRight, -20, 20') + harness(extra="    Boards();"),
         ['board uses the same position'])

    mod_code = 'void ModNotice () { UIDisplayMessage(PlayerGroupAll(), c_messageAreaError, StringToText("[FAIL] production")); }\n'
    case('code identical to the embedded mod is ignored', mod_code + harness(), mod=files(mod_code))
    case('test code that differs from the mod is still checked',
         mod_code.replace('production', 'test result') + harness(), ['sends per-check results'], mod=files(mod_code))

    loc = files(harness(extra='    UIDisplayMessage(PlayerGroupAll(), c_messageAreaChat, StringExternal("Param/Result"));'))
    loc['enUS.SC2Data\\LocalizedData\\GameStrings.txt'] = b'Param/Result=[PASS] U01\n'
    rows = D.rows_for(loc)
    ok(len(rows) == 1 and rows[0][0] == 'FAIL' and 'sends per-check results' in rows[0][1],
       'GEN-TEST-09 localized per-check message fails' + ('' if len(rows) == 1 and rows[0][0] == 'FAIL' else ' (%r)' % (rows,)))

    from sc2forge.mission import MapProject
    from sc2forge import reader, mpq
    import checks as CK

    with tempfile.TemporaryDirectory() as tmp:
        good = harness()
        bad = harness(
            extra='    UIDisplayMessage(PlayerGroupAll(), c_messageAreaDebug, StringToText(full));',
            setup=SETUP.replace('700, 300, c_anchorTop, 0, 86', '700, 300, c_anchorTop, 0, 20'))

        def build(name, code):
            m = MapProject('Display Arena', 64, 64, tileset='VolcanoIsle', kind='mission', seed=7)
            m.player(1, 'Terr', 'Tester', start=(16.5, 16.5))
            m.mission_code(code + '\nvoid vsf_MissionStart () { StartDisplay(); }\n')
            p = os.path.join(tmp, name)
            m.build(p, write_components=False, tts=False)
            return p

        gp = build('Good_UnitTest.SC2Map', good)
        bp = build('Bad_UnitTest.SC2Map', bad)
        import run_all
        for label, p, expected in (('good', gp, 'PASS'), ('bad', bp, 'FAIL')):
            rows = [r for r in run_all.run(p, ('map',)) if r['check'] == 'unittest_display']
            statuses = [r['status'] for r in rows]
            if expected == 'PASS':
                valid = statuses == ['PASS']
            else:
                valid = (len(rows) == 4 and all(s == 'FAIL' for s in statuses)
                         and any('dialog overlaps' in r['msg'] for r in rows)
                         and sum('can cover messages' in r['msg'] for r in rows) == 2
                         and sum('sends per-check results' in r['msg'] for r in rows) == 1)
            ok(valid, 'GEN-TEST-09 generated %s map through run_all: %s' % (label, rows))

        cmd = [sys.executable, os.path.join(ROOT, 'tools', 'checks', 'checks_unittest_display.py')]
        for label, p, code in (('good', gp, 0), ('bad', bp, 1), ('missing', os.path.join(tmp, 'missing.SC2Map'), 2)):
            r = subprocess.run(cmd + [p], capture_output=True, text=True)
            ok(r.returncode == code, 'GEN-TEST-09 command line %s exits %d (got %d)' % (label, code, r.returncode))

        with contextlib.redirect_stdout(io.StringIO()):
            stopped = False
            try:
                D.require_display(bp)
            except SystemExit as e:
                stopped = e.code == 1
            continued = D.require_display(gp)
        ok(stopped and continued[0][0] == 'PASS', 'GEN-TEST-09 build gate stops a bad display and accepts a good one')

        # Renaming the map must not hide a test that records PASS and FAIL results.
        renamed = os.path.join(tmp, 'Renamed.SC2Map')
        os.replace(bp, renamed)
        ok(any(s == 'FAIL' for s, _ in D.check_map(CK.Ctx(renamed))),
           'GEN-TEST-09 unit test is detected from its script when the file name differs')

        normal = reader.read_map(gp).files
        normal['MapScript.galaxy'] = b'void Init () { DialogCreate(100, 100, c_anchorTop, 0, 0, false); DialogCreate(100, 100, c_anchorTop, 0, 0, false); }\n'
        np = os.path.join(tmp, 'NormalMission.SC2Map')
        mpq.write(np, normal)
        rows = D.check_map(CK.Ctx(np))
        ok(rows == [('PASS', 'GEN-TEST-09 not a unit test map')],
           'GEN-TEST-09 normal mission is outside the unit test display check (%r)' % (rows,))

        import selftest_unittest_coverage as COV
        mp = os.path.join(tmp, 'mod')
        for n, b in COV.mod().items():
            p = os.path.join(mp, *n.split('\\'))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, 'wb') as f:
                f.write(b)
        refs = 'void Refs () {\n' + ''.join('    Test("%s");\n' % i for i in COV.IDS) + '}\nvoid Test (string id) {}\n'
        for label, code in (('good', good), ('bad', bad)):
            tp = os.path.join(tmp, label + '.galaxy')
            with open(tp, 'w', encoding='utf8') as f:
                f.write(code + refs)
            r = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'checks', 'check_mod.py'), mp, '--unittest', tp],
                               capture_output=True, text=True)
            display = [line for line in r.stdout.splitlines() if 'GEN-TEST-09' in line]
            failed = [line for line in display if line.startswith('FAIL')]
            if label == 'good':
                ok(len(display) == 1 and display[0].startswith('PASS'),
                   'GEN-TEST-09 check_mod --unittest accepts a good display (%r)' % (display,))
            else:
                ok(r.returncode == 1 and len(failed) == 4,
                   'GEN-TEST-09 check_mod --unittest rejects a bad display (%r)' % (display,))

    rows = D.rows_for({'empty.txt': b''})
    ok(len(rows) == 1 and rows[0][0] == 'FAIL' and 'no Galaxy script' in rows[0][1],
       'GEN-TEST-09 unreadable test input fails')


if __name__ == '__main__':
    result = []
    def ok(c, m):
        result.append(bool(c))
        print(('PASS ' if c else 'FAIL ') + m)
    run_tests(ok)
    print('%d/%d passed' % (sum(result), len(result)))
    sys.exit(0 if all(result) else 1)
