"""Small component files: .version files, DocumentHeader, DocumentInfo, ComponentList, Preload, GameStrings, Minimap."""
import struct, time
import numpy as np

# Format constants as found in editor-saved maps (values are format markers, not map content).
VERSION_BUILD, VERSION_MAJOR, VERSION_MINOR = 45699, 3, 98
VERSION_CODES = {'DocumentInfo': 'info', 'GameData': 'gada', 'GameText': 'text', 'MapInfo': 'mapi',
                 'Objects': 'plob', 'Regions': 'regi', 'Triggers': 'trig', 't3Terrain': 'terr'}
# Dependency order as in Blizzard's own maps (Simple128 etc.): base mod first, newest last, so newer data overrides
# older data; the dependencies check enforces this order. "UI: Failed to locate specified Desc [PremiumIcon]" is NOT
# caused by this order (it came back with it, in Kessel's Rest and Hollin Reach v1): see docs/format/components.md.
DEPENDENCIES = ['bnet:Liberty (Mod)/0.0/999,file:Mods/Liberty.SC2Mod', 'bnet:Swarm (Mod)/0.0/999,file:Mods/Swarm.SC2Mod',
                'bnet:Void (Mod)/0.0/999,file:Mods/Void.SC2Mod', 'bnet:Void Multi (Mod)/0.0/999,file:Mods/VoidMulti.SC2Mod']
# The Hercules (TotalCargoSpace 30) exists only in the Liberty campaign and Allied Commanders data, not in the mods above;
# a map that flies Hercules drops adds this dependency (Blizzard's traynor01 does). MapProject.hercules().
LIBERTY_CAMPAIGN = 'bnet:Liberty (Campaign)/0.0/999,file:Campaigns/Liberty.SC2Campaign'

def version_file(code, entries=8, ts=None):
    return b'cdes' + code[::-1].encode() + struct.pack('<9I', 2, VERSION_BUILD, VERSION_MAJOR, VERSION_MINOR, 0, VERSION_BUILD,
                                                       entries, int(ts or time.time()), 1)

def version_files(ts=None):
    return {name + '.version': version_file(code, ts=ts) for name, code in VERSION_CODES.items()}

def document_header(strings, deps=DEPENDENCIES):
    """strings: ordered {key: value} with DocInfo/Name, DocInfo/DescShort, DocInfo/DescLong, MapInfo/PlayerNN/Name."""
    head = b'H2CS' + struct.pack('<I', 8) + b'2S\x00\x00' + bytes([4, 3, 0x12, 0]) + struct.pack('<III', 57195, 57195, 0)
    head += bytes.fromhex('d8b8588dd8b8588d') + struct.pack('<III', 2, 0, len(deps)) + b''.join(d.encode() + b'\0' for d in deps)
    body = struct.pack('<I', len(strings))
    for k, v in strings.items():
        kb, vb = k.encode(), v.encode('utf-8')
        body += struct.pack('<H', len(kb)) + kb + b'SUne' + struct.pack('<H', len(vb)) + vb
    return head + body

def document_info(deps=DEPENDENCIES):
    return ('<?xml version="1.0" encoding="utf-8"?>\n<DocInfo>\n    <ModType>\n        <Value>Interface</Value>\n    </ModType>\n'
            '    <Dependencies>\n' + ''.join('        <Value>%s</Value>\n' % d for d in deps) + '    </Dependencies>\n</DocInfo>\n').encode()

def component_list():
    rows = [('gada', 'GameData'), ('text" Locale="enUS', 'GameText'), ('info', 'DocumentInfo'), ('mapi', 'MapInfo'),
            ('trig', 'Triggers'), ('terr', 't3Terrain.xml'), ('regi', 'Regions'), ('plob', 'Objects')]
    s = '<?xml version="1.0" encoding="us-ascii"?>\r\n<Components>\r\n' + ''.join(
        '    <DataComponent Type="%s">%s</DataComponent>\r\n' % r for r in rows) + '</Components>'
    return s.encode()

def preload(terrain_id, unit_types):
    return ('<?xml version="1.0" encoding="us-ascii"?>\n<Preload>\n<Actor id="SYSTEM_ActorConfig"/>\n<Terrain id="%s"/>\n' % terrain_id
            + ''.join('<Unit id="%s"/>\n' % t for t in sorted(set(unit_types))) + '</Preload>\n').encode()

def strings_txt(d):
    return ('\n'.join('%s=%s' % (k, v.replace('\n', '<n/>')) for k, v in sorted(d.items())) + '\n').encode('utf-8')

def tga(img):
    """Minimap.tga like Blizzard's: uncompressed 24-bit, top-left origin (descriptor 0x20), rows top first."""
    H, W, _ = img.shape
    hdr = struct.pack('<BBBHHBHHHHBB', 0, 0, 2, 0, 0, 0, 0, 0, W, H, 24, 0x20)
    bgr = np.dstack([img[:, :, 2], img[:, :, 1], img[:, :, 0]])
    return hdr + bgr.astype(np.uint8).tobytes()
