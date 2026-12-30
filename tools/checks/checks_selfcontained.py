#!/usr/bin/env python3
"""GEN-PKG-01: delivered maps (main maps and unit test maps) contain all custom mod content themselves.

  python3 tools/checks/checks_selfcontained.py <delivery.zip | map.SC2Map | map folder> [...]

FAIL when a delivery ZIP contains a .SC2Mod, a .SC2Campaign or a Mods folder, or when a map's DocumentInfo or
DocumentHeader depends on anything other than Blizzard's own mods and campaigns. No exceptions: embed the data.
Exit codes: 0 pass, 1 failure, 2 usage. Static only: does not prove the map loads in game.
"""
import os, re, sys, struct, tempfile, zipfile, io
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'lib'))
from sc2forge import reader

RULE = 'GEN-PKG-01'
# Blizzard data that ships with the game: (Battle.net name, file path).
_PAIRS = [
    ('Core (Mod)', 'Mods/Core.SC2Mod'),
    ('Liberty (Mod)', 'Mods/Liberty.SC2Mod'),
    ('Swarm (Mod)', 'Mods/Swarm.SC2Mod'),
    ('Void (Mod)', 'Mods/Void.SC2Mod'),
    ('Liberty Multi (Mod)', 'Mods/LibertyMulti.SC2Mod'),
    ('Swarm Multi (Mod)', 'Mods/SwarmMulti.SC2Mod'),
    ('Void Multi (Mod)', 'Mods/VoidMulti.SC2Mod'),
    ('Balance Multi (Mod)', 'Mods/BalanceMulti.SC2Mod'),
    ('Liberty (Campaign)', 'Campaigns/Liberty.SC2Campaign'),
    ('Swarm (Campaign)', 'Campaigns/Swarm.SC2Campaign'),
    ('Void (Campaign)', 'Campaigns/Void.SC2Campaign'),
    ('Liberty Story (Campaign)', 'Campaigns/LibertyStory.SC2Campaign'),
    ('Swarm Story (Campaign)', 'Campaigns/SwarmStory.SC2Campaign'),
    ('Void Story (Campaign)', 'Campaigns/VoidStory.SC2Campaign'),
    ('Swarm Story Util (Mod)', 'Campaigns/SwarmStoryUtil.SC2Mod'),
    ('Allied Commanders (Mod)', 'Mods/AlliedCommanders.SC2Mod'),
    ('Void Prologue (Mod)', 'Mods/VoidPrologue.SC2Mod'),
    ('Nova Story Assets (Mod)', 'Mods/NovaStoryAssets.SC2Mod'),
    ('Campaign Common (Mod)', 'Mods/MissionPacks/CampaignCommon.SC2Mod'),
    ('Nova Campaign (Mod)', 'Mods/MissionPacks/NovaCampaign.SC2Mod'),
    ('War3 (Mod)', 'Mods/War3.SC2Mod'),
    ('War3 Data (Mod)', 'Mods/War3Data.SC2Mod'),
]
BLIZZARD_FILES = {f.lower() for _, f in _PAIRS}
BLIZZARD_BNET = {n.lower(): f.lower() for n, f in _PAIRS}


def blizzard_dependency(dep):
    """True only if every part names the same Blizzard mod or campaign."""
    parts = [p.strip() for p in dep.strip().split(',')]
    if not parts or any(not p for p in parts):
        return False
    resolved = set()
    for p in parts:
        low = p.replace('\\', '/').lower()
        if low.startswith('file:'):
            f = low[5:]
            if f not in BLIZZARD_FILES:
                return False
            resolved.add(f)
        elif low.startswith('bnet:'):
            m = re.fullmatch(r'bnet:(.+?)(?:/[0-9.]+/[0-9]+)?', low)
            if not m or m.group(1) not in BLIZZARD_BNET:
                return False
            resolved.add(BLIZZARD_BNET[m.group(1)])
        else:
            return False
    return len(resolved) == 1


def header_dependencies(b):
    if not b or b[:4] != b'H2CS' or len(b) < 48:
        raise ValueError('unreadable DocumentHeader')
    count = struct.unpack_from('<I', b, 44)[0]
    if count > 256:
        raise ValueError('unreadable DocumentHeader dependency count')
    pos = 48
    out = []
    for _ in range(count):
        end = b.find(b'\0', pos)
        if end < 0:
            raise ValueError('truncated DocumentHeader dependency list')
        out.append(b[pos:end].decode('utf-8', 'replace'))
        pos = end + 1
    return out


def check_files(files, label='map'):
    rows = []
    fs = {k.replace('/', '\\').lower(): v for k, v in files.items()}
    lists = {}
    try:
        if 'documentinfo' not in fs:
            raise ValueError('DocumentInfo is missing')
        root = ET.fromstring(fs['documentinfo'])
        lists['DocumentInfo'] = [(v.text or '').strip() for d in root.iter('Dependencies') for v in d if v.tag == 'Value']
    except Exception as e:
        rows.append(('FAIL', '%s %s: cannot read dependencies from DocumentInfo: %s' % (RULE, label, e)))
    try:
        if 'documentheader' not in fs:
            raise ValueError('DocumentHeader is missing')
        lists['DocumentHeader'] = header_dependencies(fs['documentheader'])
    except Exception as e:
        rows.append(('FAIL', '%s %s: cannot read dependencies from DocumentHeader: %s' % (RULE, label, e)))
    bad = []
    for where, deps in lists.items():
        for d in deps:
            if not blizzard_dependency(d):
                bad.append('%s: %s' % (where, d))
    if bad:
        rows.append(('FAIL', '%s %s depends on non-Blizzard data (%s). Embed all mod data, assets, scripts and strings into the map and remove this dependency.' % (RULE, label, '; '.join(bad))))
    if len(lists) == 2 and sorted(lists['DocumentInfo']) != sorted(lists['DocumentHeader']):
        rows.append(('FAIL', '%s %s: DocumentInfo and DocumentHeader list different dependencies' % (RULE, label)))
    if not rows:
        rows.append(('PASS', '%s %s depends only on Blizzard data (DocumentInfo and DocumentHeader agree)' % (RULE, label)))
    return rows


def check_map(c):
    return check_files(c.files, os.path.basename(os.path.normpath(c.path)))


def check_zip_bytes(data, label, depth=0):
    rows = []
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except Exception as e:
        return [('FAIL', '%s %s: cannot read delivery ZIP: %s' % (RULE, label, e))]
    with z:
        names = z.namelist()
        maps, folders = [], {}
        bad = []
        for n in names:
            norm = n.replace('\\', '/')
            parts = [p for p in norm.split('/') if p]
            low = [p.lower() for p in parts]
            if any(p.endswith(('.sc2mod', '.sc2campaign')) for p in low) or 'mods' in low[:-1] or (low and low[-1] == 'mods'):
                bad.append(n)
                continue
            # An unpacked map folder in the ZIP.
            idx = next((i for i, p in enumerate(low[:-1]) if p.endswith('.sc2map')), None)
            if idx is not None:
                folders.setdefault('/'.join(parts[:idx + 1]), {})['\\'.join(parts[idx + 1:])] = n
            elif low and low[-1].endswith('.sc2map'):
                maps.append(n)
        if bad:
            rows.append(('FAIL', '%s %s ships a separate mod or Mods folder: %s. Embed the content into each map.' % (RULE, label, ', '.join(bad[:8]))))
        for n in maps:
            try:
                with tempfile.TemporaryDirectory() as td:
                    p = os.path.join(td, 'map.SC2Map')
                    with open(p, 'wb') as fh:
                        fh.write(z.read(n))
                    rows += check_files(reader.read_archive(p), '%s!%s' % (label, n))
            except Exception as e:
                rows.append(('FAIL', '%s %s!%s cannot read map: %s' % (RULE, label, n, e)))
        for folder, fs in folders.items():
            rows += check_files({k: z.read(v) for k, v in fs.items()}, '%s!%s' % (label, folder))
        for n in names:
            if n.lower().endswith('.zip'):
                if depth >= 3:
                    rows.append(('FAIL', '%s %s contains too many nested ZIP archives' % (RULE, label)))
                else:
                    rows += check_zip_bytes(z.read(n), '%s!%s' % (label, n), depth + 1)
        if not maps and not folders and not any(n.lower().endswith('.zip') for n in names):
            rows.append(('FAIL', '%s %s contains no .SC2Map' % (RULE, label)))
        if not bad:
            rows.append(('PASS', '%s %s contains no separate mod or Mods folder' % (RULE, label)))
    return rows


def check(path):
    try:
        if path.lower().endswith('.zip'):
            with open(path, 'rb') as fh:
                return check_zip_bytes(fh.read(), os.path.basename(path))
        if os.path.isdir(path) or path.lower().endswith('.sc2map'):
            return check_files(reader.read_map(path).files, os.path.basename(os.path.normpath(path)))
        return [('FAIL', '%s unsupported delivery input: %s' % (RULE, os.path.basename(path)))]
    except Exception as e:
        return [('FAIL', '%s cannot check %s: %s' % (RULE, os.path.basename(path), e))]


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if not args:
        print(__doc__)
        return 2
    nf = 0
    for p in args:
        for st, msg in check(p):
            print('%-4s %s' % (st, msg))
            nf += st == 'FAIL'
    print('%d FAIL. Static only: does not prove the map loads in game.' % nf)
    return 1 if nf else 0


if __name__ == '__main__':
    sys.exit(main())
