"""Positive and negative fixtures for AI expansion placement (GEN-AI-25)."""
import os, sys, types

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
for _p in ('tools', os.path.join('tools', 'checks'), os.path.join('tools', 'lib')):
    if os.path.join(ROOT, _p) not in sys.path: sys.path.insert(0, os.path.join(ROOT, _p))

FIND = r'''
point fx_home;
point fx_FindExpansion () {
    unitgroup all = UnitGroup(null, 0, RegionEntireMap(), UnitFilterStr("ResourceHarvestable;Dead"), 0);
    int i; unit u; point pt; point best = null; fixed d; fixed bestD = 99999.0;
    for (i = 1; i <= UnitGroupCount(all, c_unitCountAll); i += 1) {
        u = UnitGroupUnit(all, i);
        if (!StringContains(UnitGetType(u), "MineralField", c_stringAnywhere, c_stringNoCase)) { continue; }
        pt = UnitGetPosition(u);
        d = DistanceBetweenPoints(fx_home, pt);
        if (d < bestD) { bestD = d; best = pt; }
    }
    return best;
}
'''

BAD = FIND + r'''
void fx_Expand (int p, unit w) {
    point mineral = fx_FindExpansion();
    point pt = UnitTypePlacementFromPoint("Hatchery", p,
        PointWithOffsetPolar(mineral, 6.0, AngleBetweenPoints(mineral, fx_home)), 8.0);
    if (pt != null) {
        UnitIssueOrder(w, OrderTargetingPoint(AbilityCommand("ZergBuild", 0), pt), c_orderQueueReplace);
    }
}
void fx_AIStep (int p, unit w) { fx_Expand(p, w); }
'''

CLIFF = r'''
    if (CliffLevel(pt) != CliffLevel(mineral)) { return; }
'''
MULTI = r'''
    int k; fixed sum = 0.0; fixed farthest = 0.0; fixed d;
    unitgroup minerals = UnitGroup("MineralField", c_playerAny, RegionCircle(mineral, 10.0), UnitFilterStr("-;Dead"), 0);
    for (k = 1; k <= UnitGroupCount(minerals, c_unitCountAll); k += 1) {
        d = DistanceBetweenPoints(pt, UnitGetPosition(UnitGroupUnit(minerals, k)));
        sum += d;
        if (d > farthest) { farthest = d; }
    }
    if (farthest > 12.0) { return; }
'''


def guarded(extra):
    return BAD.replace('    if (pt != null) {', extra + '    if (pt != null) {')


DIRECT = r'''
void fx_AIExpand (int p) {
    unit g = UnitGroupUnit(UnitGroup("VespeneGeyser", c_playerAny, RegionEntireMap(), null, 0), 1);
    fixed x = PointGetX(UnitGetPosition(g)) + 6.0;
    fixed y = PointGetY(UnitGetPosition(g));
    UnitCreate(1, "Nexus", c_unitCreateIgnorePlacement, p, Point(x, y), 0.0);
}
'''

WRAPPER = r'''
point fx_Offset (point source) { return PointWithOffset(source, 0.0, -6.0); }
void fx_Build (unit w, string hall, point target) {
    UnitIssueOrder(w, OrderTargetingPoint(AbilityCommand(hall, 0), target), c_orderQueueReplace);
}
void fx_AIExpand (unit w) {
    unit mineral = UnitGroupUnit(UnitGroup("MineralField", 0, RegionEntireMap(), null, 0), 1);
    fx_Build(w, "TerranBuild", fx_Offset(UnitGetPosition(mineral)));
}
'''

CUSTOM = r'''
void fx_AIExpand (int p, unit w, unit mineral) {
    point pt = PointWithOffset(UnitGetPosition(mineral), 6.0, 0.0);
    UnitIssueOrder(w, OrderTargetingPoint(AbilityCommand("FX_Build", 2), pt), c_orderQueueReplace);
}
'''
CUSTOM_FILES = {
    'Base.SC2Data\\GameData\\UnitData.xml': b'<Catalog><CUnit id="FX_Hall" parent="Hatchery"/><CUnit id="FX_Ore" parent="MineralField"/></Catalog>',
    'Base.SC2Data\\GameData\\AbilData.xml': b'<Catalog><CAbilBuild id="FX_Build"><InfoArray index="Build3" Unit="FX_Hall"/></CAbilBuild></Catalog>',
}

STOCK = r'''
void fx_AIExpand (int p, unit w) {
    AIExpand(p, AIGetTownLocation(p, c_townMain), "Hatchery");
    point saved = AIGetTownLocation(p, c_townMain);
    UnitIssueOrder(w, OrderTargetingPoint(AbilityCommand("ZergBuild", 0), saved), c_orderQueueReplace);
}
'''

CENTROID = r'''
void fx_AIExpand (int p, unit w) {
    unitgroup minerals = UnitGroup("MineralField", 0, RegionEntireMap(), null, 0);
    int i; int n = UnitGroupCount(minerals, c_unitCountAll); fixed sx = 0.0; fixed sy = 0.0; point q;
    for (i = 1; i <= n; i += 1) {
        q = UnitGetPosition(UnitGroupUnit(minerals, i));
        sx += PointGetX(q);
        sy += PointGetY(q);
    }
    point pt = PointWithOffset(Point(sx / IntToFixed(n), sy / IntToFixed(n)), 0.0, -7.0);
    UnitIssueOrder(w, OrderTargetingPoint(AbilityCommand("ZergBuild", 0), pt), c_orderQueueReplace);
}
'''

CASES = [
    ('resource returned by a helper and offset toward home', 'FAIL', BAD, None),
    ('coordinate offset from a geyser', 'FAIL', DIRECT, None),
    ('offset and build through helper functions', 'FAIL', WRAPPER, None),
    ('custom town hall and build ability', 'FAIL', CUSTOM, CUSTOM_FILES),
    ('cliff level only written to a log', 'FAIL',
     guarded('    fx_Log("level " + IntToString(CliffLevel(pt)));\n'), None),
    ('cliff check only in a comment', 'FAIL',
     guarded('    // if (CliffLevel(pt) != CliffLevel(mineral)) { return; }\n'), None),
    ('cliff check without multi-resource criterion', 'WARN', guarded(CLIFF), None),
    ('multi-resource criterion without cliff check', 'WARN', guarded(MULTI), None),
    ('cliff check and multi-resource criterion', 'PASS', guarded(CLIFF + MULTI), None),
    ('stock AI expansion', 'PASS', STOCK, None),
    ('centroid of several resources', 'PASS', CENTROID, None),
    ('resource position used only for scouting', 'PASS',
     FIND + 'void fx_AIScout (unit w) { UnitIssueOrder(w, OrderTargetingPoint(AbilityCommand("move", 0), '
            'PointWithOffset(fx_FindExpansion(), 6.0, 0.0)), c_orderQueueReplace); }', None),
    ('non-town-hall building near a resource', 'PASS',
     BAD.replace('AbilityCommand("ZergBuild", 0)', 'AbilityCommand("ZergBuild", 3)'), None),
    ('town hall placed beside the home base', 'PASS',
     BAD.replace('PointWithOffsetPolar(mineral, 6.0, AngleBetweenPoints(mineral, fx_home))',
                 'PointWithOffset(fx_home, 6.0, 0.0)'), None),
    ('scripted mission setup outside the AI', 'PASS',
     'void fx_InitMission (unit mineral) { UnitCreate(1, "Hatchery", c_unitCreateIgnorePlacement, 1, '
     'PointWithOffset(UnitGetPosition(mineral), 6.0, 0.0), 0.0); }', None),
    ('empty script', 'PASS', '', None),
]


def context(src, extra=None):
    files = {'MapScript.galaxy': src.encode('utf-8')}
    files.update(extra or {})
    return types.SimpleNamespace(files=files, script=src, manifest={})


def state(rows):
    states = [r[0] for r in rows]
    if 'FAIL' in states: return 'FAIL'
    if 'WARN' in states: return 'WARN'
    return 'PASS' if states else 'NONE'


def solver_tests(ok):
    import numpy as np
    import scan_expansion_spots as S

    levels = np.ones((64, 96), dtype=int)
    resources = []
    for start in (12, 60):
        for i in range(6):
            resources.append(dict(x=start + 2.0 * i, y=20.5, gas=False, lvl=1))
        resources.append(dict(x=start - 3.0, y=25.0, gas=True, lvl=1))
        resources.append(dict(x=start + 13.0, y=25.0, gas=True, lvl=1))
    bases = S.cluster_bases(resources)
    ok(len(bases) == 2 and all(len(b['res']) == 8 for b in bases),
       'expansion solver: minerals and geysers form two separate bases')
    bases.sort(key=lambda b: b['cx'])
    terrain = S.Terrain(levels, np.ones_like(levels, dtype=bool))

    # A cliff directly below the first base forces the hall to stay on the resource level.
    levels2 = levels.copy()
    levels2[28:, :45] = 2
    terrain2 = S.Terrain(levels2, np.ones_like(levels2, dtype=bool))
    flat = S.solve(bases[0], terrain)
    cliff = S.solve(bases[0], terrain2)
    ok(flat is not None and S.GAP_MIN <= flat['min_gap'] <= S.GAP_MAX,
       'expansion solver: town hall keeps the standard gap to resources')
    ok(flat is not None and abs(flat['position'][0] - bases[0]['cx']) <= 1.5,
       'expansion solver: town hall is balanced between both ends of the base')
    valid = cliff is not None and S.validate(tuple(cliff['position']), bases, terrain2, resources)['valid']
    ok(valid, 'expansion solver: whole town-hall footprint shares the resource cliff level')
    bad = S.validate((17.5, 30.5), bases, terrain2, resources)
    ok(not bad['valid'] and bad['reason'] == 'different cliff level',
       'expansion solver: position across a cliff is rejected')
    close = S.validate((17.5, 23.5), bases, terrain, resources)
    ok(not close['valid'], 'expansion solver: position too close to resources is rejected')

    blocked = S.Terrain(levels, np.zeros_like(levels, dtype=bool))
    ok(S.solve(bases[0], blocked) is None, 'expansion solver: unbuildable base has no spot')

    report = []
    for i, b in enumerate(bases, 1):
        occ = S.occupants(b, [tuple(flat['position'])] if flat else [], terrain)
        report.append(dict(base=i, center=[b['cx'], b['cy']], occupied=bool(occ),
                           spot=S.solve(b, terrain, resources)))
    nxt = S.select_next(report, (18.0, 30.0))
    ok(report[0]['occupied'] and not report[1]['occupied'] and nxt['base'] == 2,
       'expansion solver: occupied base is skipped for the next free base')


def run_tests(ok):
    import checks as K
    import checks_ai_expansion as E
    for name, expected, src, extra in CASES:
        try:
            rows = K.REGISTRY['ai_expansion_placement']['fn'](context(src, extra))
            got = state(rows)
        except Exception as ex:
            rows = repr(ex); got = 'CRASH'
        ok(got == expected, 'AI expansion check: %s -> %s%s' % (
            name, expected, '' if got == expected else ' (got %s)' % (rows,)))
    split = BAD.index('void fx_Expand')
    rows = E.expansion_findings([BAD[:split], BAD[split:]])
    ok(state(rows) == 'FAIL', 'AI expansion check: follows calls between separately packed scripts')
    solver_tests(ok)


def mutations(c, rewrite):
    path = os.path.join(c, 'MapScript.galaxy')
    return {
        'AI: expansion offset from a single resource': (
            'ai_expansion_placement', lambda: rewrite(path, lambda t: t + '\n' + BAD)),
    }


if __name__ == '__main__':
    import checks  # noqa: F401
    failed = []

    def report(cond, msg):
        print(('PASS ' if cond else 'FAIL ') + msg)
        if not cond: failed.append(msg)

    run_tests(report)
    print('selftest_ai_expansion: %d FAIL' % len(failed))
    sys.exit(1 if failed else 0)
