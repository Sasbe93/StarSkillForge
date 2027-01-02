#!/usr/bin/env python3
"""Run every check on a map. Exit code 1 on any FAIL or crashing check, 0 otherwise.

  python3 tools/checks/run_all.py output/<name>/<name>.SC2Map [--map-only] [--json report.json]
--map-only skips the delivery checks (brief, self-review, provenance) for use while building."""
import os, sys, json, argparse, traceback
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import checks as K
import checks_loading  # noqa: E402,F401  (blocking loading screen on every map, GEN-LOADING-01)
import checks_mission_opening  # noqa: E402,F401  (story opening, objective guard, enemy bases, mission test run)
import checks_planning  # noqa: E402,F401
import checks_visual_gates  # noqa: E402,F401

def run(map_path, scopes=('map', 'delivery', 'repo')):
    rows = []
    try: ctx = K.Ctx(map_path)
    except Exception as e:
        return [dict(check='load', level='structural', status='FAIL', msg='map cannot be read: %s' % e)]
    for name, r in K.REGISTRY.items():
        if r['scope'] not in scopes or ctx.kind not in r['kinds']: continue
        try: res = r['fn'](ctx) or [('FAIL', 'check returned nothing')]
        except Exception as e: res = [('FAIL', 'check crashed: %s' % ''.join(traceback.format_exception_only(type(e), e)).strip())]
        for st, msg in res: rows.append(dict(check=name, level=r['level'], status=st, msg=msg, rules=r['rules']))
    return rows

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('map'); ap.add_argument('--map-only', action='store_true'); ap.add_argument('--json')
    ap.add_argument('--emit-reports', action='store_true', help='Emit sanitized feedback reports for FAIL rows into feedback/inbox/')
    ap.add_argument('--report-inbox', default='feedback/inbox', help='Override feedback inbox directory')
    a = ap.parse_args()
    rows = run(a.map, ('map',) if a.map_only else ('map', 'delivery', 'repo'))
    for r in rows: print('%-4s %-20s [%s] %s' % (r['status'], r['check'], r['level'], r['msg']))
    nf = sum(r['status'] == 'FAIL' for r in rows); nw = sum(r['status'] == 'WARN' for r in rows)
    print('\n%d FAIL, %d WARN, %d PASS. Structural/static passes do not prove the map works in the editor or in game.' % (nf, nw, len(rows) - nf - nw))
    if a.json: json.dump(rows, open(a.json, 'w'), indent=1)
    if a.emit_reports and nf:
        try:
            _fb = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'feedback')
            if _fb not in sys.path: sys.path.insert(0, _fb)
            import report as FB_R
            FB_R.emit_from_failures([(r['check'], r['msg']) for r in rows if r['status'] == 'FAIL'], inbox=a.report_inbox, severity='error')
        except Exception: pass
    sys.exit(1 if nf or not rows else 0)

if __name__ == '__main__': main()
