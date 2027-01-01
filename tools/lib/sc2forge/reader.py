"""Read SC2 maps: an .SC2Map archive (mpyq, StormLib fallback) or an unpacked component folder."""
import os, re, struct, ctypes, tempfile, xml.etree.ElementTree as ET
import numpy as np

def _stormlib():
    from .mpq import _find_stormlib
    p = _find_stormlib()
    return ctypes.CDLL(p) if p else None

def read_archive(path):
    """Return dict name(backslash) -> bytes."""
    try:
        import mpyq
        a = mpyq.MPQArchive(path, listfile=True)
        out = {}
        for f in a.files:
            n = f.decode(); d = a.read_file(n)
            if d is not None: out[n] = d
        return out
    except Exception:
        L = _stormlib()
        if L is None: raise RuntimeError('cannot read %s with mpyq and no StormLib (external/stormlib/libstorm.so)' % path)
        return _read_storm(L, path)

def _read_storm(L, path):
    class FD(ctypes.Structure):
        _fields_ = [('cFileName', ctypes.c_char*1024), ('szPlainName', ctypes.c_char_p), ('a', ctypes.c_uint32*8)]
    H = ctypes.c_void_p; h = H()
    L.SFileOpenArchive.argtypes = [ctypes.c_char_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.POINTER(H)]
    L.SFileFindFirstFile.restype = H; L.SFileFindFirstFile.argtypes = [H, ctypes.c_char_p, ctypes.POINTER(FD), ctypes.c_char_p]
    L.SFileFindNextFile.restype = ctypes.c_bool; L.SFileFindNextFile.argtypes = [H, ctypes.POINTER(FD)]; L.SFileExtractFile.argtypes = [H, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint32]
    if not L.SFileOpenArchive(path.encode(), 0, 0x100, ctypes.byref(h)): raise RuntimeError('StormLib cannot open ' + path)
    out = {}; fd = FD(); f = L.SFileFindFirstFile(h, b'*', ctypes.byref(fd), None)
    with tempfile.TemporaryDirectory() as td:
        while f:
            n = fd.cFileName.decode(); t = os.path.join(td, 'x')
            if L.SFileExtractFile(h, fd.cFileName, t.encode(), 0): out[n] = open(t, 'rb').read()
            if not L.SFileFindNextFile(f, ctypes.byref(fd)): break
    return out

def read_folder(path):
    out = {}
    for root, _, fs in os.walk(path):
        for f in fs:
            p = os.path.join(root, f); out[os.path.relpath(p, path).replace('/', '\\')] = open(p, 'rb').read()
    return out

FORGE_DIRS = ('StarSkillForge\\', 'VibeStarForge\\')   # current folder inside maps/mods; the second is the folder written before the rename

def forge_file(files, name):
    """Content of <forge folder>\\<name> inside a map or mod, from the current or the pre-rename folder; None if absent."""
    for d in FORGE_DIRS:
        if d + name in files: return files[d + name]
    return None

def has_forge_file(files, name):
    """True if <forge folder>\\<name> exists inside a map or mod (current or pre-rename folder)."""
    return any(d + name in files for d in FORGE_DIRS)

def read_map(path):
    files = read_folder(path) if os.path.isdir(path) else read_archive(path)
    return Map(files, path)

class Map:
    def __init__(self, files, path=''):
        self.files = files; self.path = path
        self.lower = {k.lower(): k for k in files}
    def get(self, name):
        k = self.lower.get(name.lower()); return self.files.get(k) if k else None
    def has(self, name): return name.lower() in self.lower
    def text(self, name):
        d = self.get(name); return d.decode('utf-8', 'replace') if d is not None else None
    # ---- terrain ----
    def terrain_xml(self): return self.text('t3Terrain.xml') or ''
    def quantize(self):
        x = self.terrain_xml()
        qb = float(re.search(r'quantizeBias="([^"]+)"', x).group(1)); qs = float(re.search(r'quantizeScale="([^"]+)"', x).group(1))
        return qb, qs
    def heightmap(self):
        """Return (levels[vy,vx] int, height[vy,vx] float) per vertex."""
        d = self.get('t3HeightMap'); _, _, sx, sy = struct.unpack_from('<4sIII', d, 0)
        c = np.frombuffer(d[32:32 + 6*sx*sy], dtype='<u2').reshape(sy, sx, 3).astype(np.float64)
        qb, qs = self.quantize()
        h = (c[:, :, 0]*qs - qb) + (c[:, :, 1]*qs - qb)
        return c[:, :, 2].astype(int), h
    def cliff_offsets(self):
        """Return (levels[vy,vx] int, cliff offset f1[vy,vx] float): the second height channel without fine height."""
        d = self.get('t3HeightMap'); _, _, sx, sy = struct.unpack_from('<4sIII', d, 0)
        c = np.frombuffer(d[32:32 + 6*sx*sy], dtype='<u2').reshape(sy, sx, 3).astype(np.float64)
        qb, qs = self.quantize()
        return c[:, :, 2].astype(int), c[:, :, 1]*qs - qb
    def texture_grid(self):
        """Return (texture names, dominant texture index per cell) from t3SyncTextureInfo."""
        d=self.get('t3SyncTextureInfo')
        if not d or len(d)<16: return [], None
        _, _, w, h = struct.unpack_from('<4sIII', d, 0)
        rest=d[20:]; names=[]
        # Names are NUL-terminated and followed by w*h (index, 0) uint32 pairs.
        data_len=w*h*8
        raw=rest[:len(rest)-data_len] if len(rest)>=data_len else b''
        names=[x.decode('utf-8','replace') for x in raw.split(b'\0') if x]
        vals=np.frombuffer(rest[len(raw):len(raw)+data_len],dtype='<u4')
        if len(vals)<w*h*2: return names,None
        return names, vals[0::2].reshape(h,w).astype(int)
    def ramps(self): return re.findall(r'<ramp [^>]*>', self.terrain_xml())
    def cliff_cells(self): return re.findall(r'<cc i="(\d+)" f="(\d+)" cid="(\d+)" cvar="(\d+)"', self.terrain_xml())
    # ---- objects ----
    def objects(self):
        t = self.text('Objects')
        return ET.fromstring(t) if t else ET.Element('PlacedObjects')
    def mapinfo(self):
        from . import mapinfo
        return mapinfo.parse(self.get('MapInfo'))
