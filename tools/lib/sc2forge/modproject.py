"""A StarSkillForge mod (.SC2Mod): custom game data, strings, imported assets and a Galaxy library that maps include.

Layout written (same containers as editor-saved maps; see docs/format/components.md):
  ComponentList.SC2Components (gada, text), DocumentHeader, DocumentInfo (dependencies = the mod's ONE stack),
  GameData.version, GameText.version, DocumentInfo.version, Base.SC2Data/GameData/*.xml (custom entries + stock
  overrides), enUS.SC2Data/LocalizedData/GameStrings.txt (+ GameHotkeys.txt), Base.SC2Data/TriggerLibs/<name>.galaxy
  (the mod's Galaxy library; a map includes it with include "TriggerLibs/<name>") and imported assets (Assets/...).
A map uses the mod through MapProject.use_mod(): its dependencies become the mod's stack plus 'file:Mods/<file>'.
PROOF LEVEL: static only. UNVERIFIED in the editor and game: that a hand-written mod archive without a Triggers
component loads, that DocumentInfo needs no ModType for a mod, that include paths resolve into a dependency's
Base.SC2Data folder for a local mod (Blizzard's own TriggerLibs live there), and the 'file:Mods/<file>' dependency form
for a mod that is not published (place the mod in the game's Mods folder)."""
import os, json, hashlib
from . import components, mpq
from .custom import Catalog

class ModProject:
    def __init__(self, name, file_name, prefix, stack='multiplayer', description=''):
        self.name, self.file_name, self.description = name, file_name, description
        from .mission import MapProject
        self.deps = list(MapProject.STACKS[stack]); self.stack_name = stack
        self.custom = Catalog(prefix); self.custom.stack = stack
        self.galaxy = {}          # library name -> source
        self.assets = {}          # archive path -> bytes
        self.strings = {}         # extra GameStrings
        self.meta = {}            # free-form design facts for the manifest (spec table etc.)

    def dependency(self):
        """The dependency string a map writes for this mod (local, unpublished mod in the game's Mods folder)."""
        return 'file:Mods/%s' % self.file_name

    def library(self, name, source): self.galaxy[name] = source
    def asset(self, path, data): self.assets[path.replace('/', '\\')] = data

    def files(self):
        f = {}
        gs = {'DocInfo/Name': self.name, 'DocInfo/DescShort': self.name, 'DocInfo/DescLong': self.description or self.name}
        f['DocumentHeader'] = components.document_header(gs, self.deps)
        f['DocumentInfo'] = ('<?xml version="1.0" encoding="utf-8"?>\n<DocInfo>\n    <Dependencies>\n'
                             + ''.join('        <Value>%s</Value>\n' % d for d in self.deps) + '    </Dependencies>\n</DocInfo>\n').encode()
        f['ComponentList.SC2Components'] = ('<?xml version="1.0" encoding="us-ascii"?>\r\n<Components>\r\n'
                                            '    <DataComponent Type="gada">GameData</DataComponent>\r\n'
                                            '    <DataComponent Type="text" Locale="enUS">GameText</DataComponent>\r\n'
                                            '    <DataComponent Type="info">DocumentInfo</DataComponent>\r\n</Components>').encode()
        for n in ('DocumentInfo', 'GameData', 'GameText'):
            f[n + '.version'] = components.version_file(components.VERSION_CODES[n])
        f.update(self.custom.files())
        strings = dict(gs); strings.update(self.custom.strings); strings.update(self.strings)
        f['enUS.SC2Data\\LocalizedData\\GameStrings.txt'] = components.strings_txt(strings)
        if self.custom.hotkeys: f['enUS.SC2Data\\LocalizedData\\GameHotkeys.txt'] = components.strings_txt(self.custom.hotkeys)
        for n, src in self.galaxy.items(): f['Base.SC2Data\\TriggerLibs\\%s.galaxy' % n] = src.encode('utf-8')
        f.update(self.assets)
        man = dict(tool='StarSkillForge', kind='mod', name=self.name, file=self.file_name, prefix=self.custom.prefix,
                   stack=self.stack_name, deps=self.deps, custom=self.custom.meta, libraries=sorted(self.galaxy),
                   assets={k: hashlib.sha1(v).hexdigest()[:12] for k, v in self.assets.items()}, meta=self.meta)
        f['StarSkillForge\\manifest.json'] = json.dumps(man, indent=1).encode()
        return f

    def build(self, out_path, write_components=True):
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        files = self.files()
        mpq.write(out_path, files)
        if write_components:
            d = out_path[:-len('.SC2Mod')] + '_components' if out_path.endswith('.SC2Mod') else out_path + '_components'
            for k, v in files.items():
                p = os.path.join(d, *k.split('\\')); os.makedirs(os.path.dirname(p), exist_ok=True)
                open(p, 'wb').write(v)
        return files
