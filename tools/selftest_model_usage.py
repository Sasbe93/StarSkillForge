#!/usr/bin/env python3
"""Selftest for GEN-MOD-12b: imported models used as main, portrait, placement or placeholder models."""
import os, sys, tempfile
from unittest import mock

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path[:0] = [os.path.join(ROOT, 'tools'), os.path.join(ROOT, 'tools', 'checks'), os.path.join(ROOT, 'tools', 'lib')]
import check_mod as CM
import measure_liquid as ML
from sc2forge import components


def put(root, name, data):
    p = os.path.join(root, *name.split('/'))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'wb') as fh:
        fh.write(data.encode() if isinstance(data, str) else data)


def result(actor):
    with tempfile.TemporaryDirectory() as tmp:
        mod = os.path.join(tmp, 'Example.SC2Mod')
        mp = os.path.join(tmp, 'Example.SC2Map')
        data = '<Catalog><CModel id="VSF_BuildingModel"><Model value="Assets\\Units\\VSF_Building.m3"/></CModel>' + actor + '</Catalog>'
        for root in (mod, mp):
            put(root, 'DocumentInfo', components.document_info())
            put(root, 'DocumentHeader', components.document_header({}, components.DEPENDENCIES))
            put(root, 'Base.SC2Data/GameData/ModelData.xml', data)
            put(root, 'Assets/Units/VSF_Building.m3', b'MDLX fixture')
        with mock.patch.object(CM, '_merged_triggerlibs', return_value=(None, lambda: None)), \
             mock.patch.object(CM, '_strict_galaxy_check', return_value=[]), \
             mock.patch.object(ML, 'measure', return_value={'liquid_share': 0, 'liquid_mask': None, 'open_mask': None}):
            rows = CM.run_map(mod, mp)
        return [(s, m) for s, m in rows if 'GEN-MOD-12b' in m]


def run_tests(ok):
    for tag in ('Model', 'PortraitModel', 'PlacementModel', 'PlaceholderModel'):
        rows = result('<CActorUnit id="VSF_Building"><%s value="VSF_BuildingModel"/></CActorUnit>' % tag)
        ok(any(s == 'PASS' for s, _ in rows) and not any(s == 'FAIL' for s, _ in rows),
           'GEN-MOD-12b actor %s counts as model usage (%s)' % (tag, rows))
    for label, actor in (
        ('unused model', '<CActorUnit id="VSF_Building"><Model value="OtherModel"/></CActorUnit>'),
        ('prefix of another model id', '<CActorUnit id="VSF_Building"><PlacementModel value="VSF_BuildingModelOther"/></CActorUnit>'),
        ('unrelated actor field', '<CActorUnit id="VSF_Building"><Unrelated value="VSF_BuildingModel"/></CActorUnit>'),
    ):
        rows = result(actor)
        ok(any(s == 'FAIL' and 'no map actor uses the model' in m for s, m in rows),
           'GEN-MOD-12b %s still fails (%s)' % (label, rows))


if __name__ == '__main__':
    results = []
    def ok(cond, msg):
        results.append(bool(cond)); print(('PASS ' if cond else 'FAIL ') + str(msg))
    run_tests(ok)
    print('selftest_model_usage: %d FAIL of %d' % (results.count(False), len(results)))
    sys.exit(0 if all(results) else 1)
