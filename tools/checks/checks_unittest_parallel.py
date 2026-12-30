#!/usr/bin/env python3
"""GEN-TEST-10: unit test maps run independent checks in parallel isolated cells (up to 6).

  python3 tools/checks/checks_unittest_parallel.py <UnitTest.SC2Map|test.galaxy> [--mod <mod.SC2Mod>]

Static only: verifies parallel cell scheduling, per-cell state arrays and cell-scoped unit scans/cleanup
(no RegionEntireMap() unit-group scans or clears in test harness code). Does not prove in-game runtime.
Exit codes: 0 pass, 1 failure, 2 unreadable input.
"""
import argparse, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path[:0] = [HERE, os.path.join(ROOT, 'tools', 'lib')]
import check_unittest_coverage as UTC
import checks_unittest_display as UTD

MIN_PARALLEL_CELLS = 2
TARGET_PARALLEL_CELLS = 6


def _strip_comments(text):
    text = re.sub(r'/\*.*?\*/', ' ', text, flags=re.S)
    text = re.sub(r'//[^\n]*', ' ', text)
    return text


def _extract_functions(code):
    """Return list of (name, start_line, body_text) for top-level Galaxy functions."""
    funcs = []
    # Match function header: <ret> <name> (<params>) {
    pat = re.compile(r'(?:^|\n)\s*(?:static\s+)?[A-Za-z_]\w*(?:\s*\[[^\]]*\])?\s+([A-Za-z_]\w*)\s*\([^;{}]*\)\s*\{')
    for m in pat.finditer(code):
        name = m.group(1)
        if name in ('if', 'for', 'while', 'else', 'switch'):
            continue
        start = m.end()
        depth = 1
        i = start
        n = len(code)
        while i < n and depth:
            ch = code[i]
            if ch == '"':
                i += 1
                while i < n and code[i] != '"':
                    if code[i] == '\\':
                        i += 1
                    i += 1
            elif ch == '{':
                depth += 1
            elif ch == '}':
                depth -= 1
            i += 1
        line = code[:m.start()].count('\n') + 1
        funcs.append((name, line, code[start:i - 1]))
    return funcs


def _extract_constants(code):
    consts = {}
    for m in re.finditer(r'\bconst\s+int\s+([A-Za-z_]\w*)\s*=\s*(\d+)\s*;', code):
        consts[m.group(1)] = int(m.group(2))
    return consts


def _resolve_int(tok, consts):
    tok = tok.strip()
    if tok.isdigit():
        return int(tok)
    return consts.get(tok)


def _harness_code(files, mod=None):
    """Return combined unit-test Galaxy source with embedded mod functions removed when mod is given."""
    texts = UTD.script_texts(files)
    if not texts:
        return ''
    mod_funcs = set()
    if mod:
        for _, mt in UTD.script_texts(mod):
            for fn, _, _ in _extract_functions(_strip_comments(mt)):
                mod_funcs.add(fn)
    parts = []
    for _, raw in texts:
        # If an embedded mod marker exists, keep the harness portion after it too,
        # while still stripping any mod-defined functions if --mod was given.
        clean = _strip_comments(raw)
        if mod_funcs:
            # Blank out functions whose names belong to the mod
            for fn, _, body in _extract_functions(clean):
                if fn in mod_funcs:
                    clean = clean.replace(body, ' /* mod */ ', 1)
        elif '// ===== end library =====' in raw:
            idx = raw.find('// ===== end library =====')
            clean = _strip_comments(raw[idx:])
        parts.append(clean)
    return '\n'.join(parts)


def check_files(files, mod=None):
    """Check unit test script files for GEN-TEST-10 parallel isolated cells."""
    code = _harness_code(files, mod=mod)
    if not code.strip():
        return [('FAIL', 'GEN-TEST-10 no Galaxy script found in unit test')]

    consts = _extract_constants(code)
    funcs = _extract_functions(code)
    func_map = {name: (line, body) for name, line, body in funcs}
    fails = []

    # 1. Detect parallel cell/lane execution capacity
    # Pattern A: multiple distinct periodic/timer triggers for cells/lanes
    periodic_trigs = []
    for m in re.finditer(r'([A-Za-z_]\w*)\s*=\s*TriggerCreate\(\s*"([^"]+)"\s*\)\s*;\s*TriggerAddEventTime(?:Periodic|Timer)\s*\(\s*\1\b', code):
        periodic_trigs.append(m.group(2))
    # Also count TriggerCreate("...") inside a loop that attaches TriggerAddEventTimePeriodic
    loop_trigs = 0
    for m in re.finditer(r'for\s*\([^;]*;\s*[A-Za-z_]\w*\s*<\s*([A-Za-z0-9_]+)\s*;[^)]*\)\s*\{([^{}]*(?:\{[^{}]*\}[^{}]*)*)\}', code):
        lim = _resolve_int(m.group(1), consts)
        body = m.group(2)
        if lim and lim >= MIN_PARALLEL_CELLS and 'TriggerCreate' in body and 'TriggerAddEventTime' in body:
            loop_trigs = max(loop_trigs, lim)

    # Pattern B: a periodic handler that loops over >= 2 cell/lane slots with per-cell array state
    loop_cells = 0
    for tname in periodic_trigs:
        if tname in func_map:
            _, tbody = func_map[tname]
            for m in re.finditer(r'for\s*\([^;]*;\s*[A-Za-z_]\w*\s*<\s*([A-Za-z0-9_]+)\s*;[^)]*\)', tbody):
                lim = _resolve_int(m.group(1), consts)
                if lim and lim >= MIN_PARALLEL_CELLS:
                    loop_cells = max(loop_cells, lim)

    # Pattern C: explicit parallel cell/lane array declarations (e.g. region[6] cellReg; bool[6] busy;)
    cell_arrays = []
    for m in re.finditer(r'\b(?:region|point|bool|int|unit)\s*\[\s*([A-Za-z0-9_]+)\s*\]\s*([A-Za-z_]\w*)\s*;', code):
        sz = _resolve_int(m.group(1), consts)
        if sz and MIN_PARALLEL_CELLS <= sz <= 32:
            cell_arrays.append((sz, m.group(2)))

    # Filter periodic triggers that look like test/cell runners (exclude chat/unit-created/UI-only timers)
    distinct_periodic = sorted(set(periodic_trigs))
    # Count periodic triggers whose handler does not just update UI/camera
    runner_trigs = [t for t in distinct_periodic if not re.search(r'(?:ui|cam|hud|chat)$', t, re.I)]
    concurrent_slots = max(len(runner_trigs), loop_trigs, loop_cells)

    if concurrent_slots < MIN_PARALLEL_CELLS:
        fails.append(
            'GEN-TEST-10 unit test uses a serial scheduler (%d concurrent cell slot%s found); '
            'run independent checks in parallel isolated cells (up to %d) using independent triggers or a multi-cell loop'
            % (concurrent_slots, '' if concurrent_slots == 1 else 's', TARGET_PARALLEL_CELLS)
        )
    elif not cell_arrays:
        fails.append(
            'GEN-TEST-10 parallel test triggers (%d) have no per-cell state arrays; '
            'store cell regions, active steps and unit handles in per-cell arrays so cells cannot overwrite each other'
            % concurrent_slots
        )

    # 2. Cell-scoped region isolation: forbid RegionEntireMap() in unit scans, counts or creep clears
    # (VisRevealerCreate(..., RegionEntireMap()) is allowed for full-map vision.)
    entire_map_scans = []
    for fname, line, body in funcs:
        # Skip non-test functions if identifiable? All remaining functions are harness code.
        for m in re.finditer(r'\b(UnitGroup|UnitGroupCount|UnitGroupAlliance|CreepModify)\s*\([^;]*?\bRegionEntireMap\s*\(\s*\)', body):
            off = body[:m.start()].count('\n')
            entire_map_scans.append('%s (line %d: %s with RegionEntireMap)' % (fname, line + off, m.group(1)))
    if entire_map_scans:
        fails.append(
            'GEN-TEST-10 unit test scans or clears RegionEntireMap() in %s; '
            'each cell must count and clean up only inside its own isolated cell region'
            % '; '.join(entire_map_scans[:5])
        )

    # 3. Require cell/lane regions to exist (RegionRect / RegionCircle / RegionFromId)
    has_cell_regions = bool(re.search(r'\b(RegionRect|RegionCircle|RegionFromId)\s*\(', code))
    if concurrent_slots >= MIN_PARALLEL_CELLS and not has_cell_regions:
        fails.append(
            'GEN-TEST-10 parallel unit test defines no per-cell regions (RegionRect/RegionCircle/RegionFromId); '
            'give each cell its own region for isolated unit counting and cleanup'
        )

    if fails:
        return [('FAIL', f) for f in fails]
    return [(
        'PASS',
        'GEN-TEST-10 unit test schedules checks in %d parallel isolated cells with per-cell state and cell-scoped regions '
        '(static; does not prove in-game runtime)' % concurrent_slots,
    )]


def rows_for(test, mod=None):
    try:
        files = UTC.load(test)
        if not UTD.script_texts(files) and 'Triggers' not in UTC.norm(files):
            if isinstance(test, str) and test.lower().endswith('.json'):
                return [('PASS', 'GEN-TEST-10 JSON test data has no script; run the check on the built unit test map')]
            raise UTC.InputError('no Galaxy script found in the unit test')
        return check_files(files, mod=mod)
    except Exception as e:
        return [('FAIL', 'GEN-TEST-10 cannot check parallel unit test cells: %s. Fix: pass a readable unit test map or Galaxy script' % e)]


def check_map(c):
    try:
        if not UTD.is_unit_test(c.path, c.files):
            return [('PASS', 'GEN-TEST-10 not a unit test map')]
        return check_files(c.files)
    except Exception as e:
        return [('FAIL', 'GEN-TEST-10 cannot check parallel unit test cells: %s. Fix: repair the unreadable map or script' % e)]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0], epilog=__doc__.split('\n', 1)[1],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('test', help='unit test map, component folder or dedicated Galaxy script')
    ap.add_argument('--mod', help='embedded mod; mod functions are excluded from harness checks')
    args = ap.parse_args(argv)
    try:
        files = UTC.load(args.test)
        mod = UTC.load(args.mod) if args.mod else None
        if not UTD.script_texts(files) and 'Triggers' not in UTC.norm(files):
            raise UTC.InputError('no Galaxy script found in the unit test')
        rows = check_files(files, mod=mod)
    except UTC.InputError as e:
        print('FAIL GEN-TEST-10 %s' % e, file=sys.stderr)
        return 2
    except Exception as e:
        print('FAIL GEN-TEST-10 cannot check parallel unit test cells: %s' % e, file=sys.stderr)
        return 1
    for st, msg in rows:
        print('%s %s' % (st, msg))
    return 1 if any(st == 'FAIL' for st, _ in rows) else 0


if __name__ == '__main__':
    sys.exit(main())
