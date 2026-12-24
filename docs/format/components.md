# Archive and components

## Container
- Blizzard ladder and melee maps: MPQ with a 208-byte header, header field `format_version = 3` (StormLib calls this
  "MPQ version 4"), sector size shift 5, with `(listfile)` and `(attributes)`. Some ladder maps use compression types
  `mpyq` cannot read; StormLib reads all of them.
- The library writes this container through StormLib when it is available (`external/stormlib`), otherwise a plain
  MPQ v1 archive (accepted by the game; whether the editor cares is **unverified**).

## Component files of an editor-saved map
`ComponentList.SC2Components`, `DocumentHeader`, `DocumentInfo` (+`.version`), `MapInfo` (+`.version`), `Objects`
(+`.version`), `Regions` (+`.version` when regions exist), `Triggers` (+`.version`), `GameData.version`,
`GameText.version`, `t3Terrain.xml` (+`t3Terrain.version`), `t3HeightMap`, `t3SyncHeightMap`, `t3SyncCliffLevel`,
`t3CellFlags`, `t3TextureMasks`, `t3SyncTextureInfo`, `t3VertCol`, `t3Water`, `t3HardTile`, `t3FluffDoodad`,
`MapScript.galaxy`, `Minimap.tga`, `Preload.xml`, `enUS.SC2Data/LocalizedData/GameStrings.txt` and
`TriggerStrings.txt`, optional `Base.SC2Data/GameData/*.xml` and imported assets.

`ComponentList.SC2Components`: UTF-8, CRLF, no trailing newline, entries `<DataComponent Type="code">Name</...>`
with codes `gada text info mapi trig terr regi plob` (and `attr aiai uiui` when present).

## `.version` files (44 bytes)
`"cdes"`, the component type code byte-reversed (`ofni` info, `adag` gada, `txet` text, `ipam` mapi, `bolp` plob,
`iger` regi, `girt` trig, `rret` terr), then u32 values: format 2, build, major, minor, patch, build again,
entry count, unix timestamp, terminal 1. The library writes format 2, build 45699, version 3.98.0 and 8 entries,
as in editor-saved maps. Every ladder and melee map has all of them. The editor reads the Objects,
Regions and Triggers ones itself (community docs: `VersionFile__GetMaxTimestamp`).

## DocumentHeader (binary, `H2CS`, version 8)
Fixed header (`H2CS`, u32 8, `2S\0\0`, 4 bytes, two u32 build values, u32 0, 8 bytes, u32 2, u32 0, u32 dependency
count - copied as format markers; their meaning is not decoded), then dependency strings (`bnet:Liberty (Mod)/0.0/999,file:Mods/Liberty.SC2Mod`, ...), then a u32 count
of localized entries, each `u16 len, key, 4-byte locale tag ("SUne" = enUS), u16 len, value` for `DocInfo/Name`,
`DocInfo/DescShort`, `DocInfo/DescLong`, `MapInfo/PlayerNN/Name`. These strings show in the map browser; a copied
header keeps the template's name.

## MapInfo (binary, version 39)
Size, playable bounds, lighting id (stored where the community parser says `map_description`; it must be a CLight id
such as `MarSara`), player entries (controller id, control type 1 user / 2 computer / 3 neutral / 4 hostile, team,
race, colour, start location id, AI personality), and an integrity hash
`len(lighting)+7*h+2*(dx^2+dy^2)+3*w-popcount(flags)-17`. The library writes MapInfo from scratch with the player
list derived from the objects.

## Measured on Blizzard maps (v2)
- **Dependency order** in DocumentInfo: base mod first, newest last (`Liberty`, `Swarm`, `Void`, `VoidMulti` on
  Simple128; `Void` only on Empty128).
- **"UI: Failed to locate specified Desc [PremiumIcon]" (corrected after Kessel's Rest).** The old guess (wrong
  dependency order) was wrong: the message came back with the corrected order. `PremiumIcon` exists only in Blizzard's
  own lobby layouts in core.sc2mod (Glue: LobbyListTemplates, CustomGamesTemplates, ScreenBattleLobby,
  BattleMapProfilePremiumPanel; e.g. the animation template `PremiumIconPulseTemplate` names a frame `PremiumIcon`
  that is not inside the template). StarSkillForge maps ship no SC2Layout file and hook no UI frame (check
  `ui_layout_refs`), so the message most likely comes from the game client, not from the map. Not proven: the owner
  can confirm by starting a new empty map from the editor (File > New, Test Document); if the same red line appears,
  it is the client's and harmless.
  Hollin Reach v1 (2026-12-09) showed it again: corrected dependency order, no SC2Layout file, no frame hookup, and the same `ModType Interface` DocumentInfo as editor-saved templates (`ref/tpl`). The frame `PremiumIcon` lives in `Glue/ScreenBattleLobby.SC2Layout` and uses `StandardElementsTemplates/PremiumMapSmallIconTemplate`; the client's lobby/Battle.net map-profile UI raises it, the map cannot avoid it. Treat it as client noise; the only open proof is an empty editor map in the owner's client.
  **Status after Hollin Reach v2 (2026-12-09, honest): UNPROVEN and not dismissed.** The owner saw the red line again in
  v2. The evidence so far is only static: the map ships no UI file, and the name occurs only in Core Glue layouts
  (BattleMapProfilePremiumPanel, LobbyListTemplates, CustomGamesLobbies, ScreenBattleLobby, CustomGamesTemplates).
  Candidate mechanisms, none verified: root-level `PremiumIconPulseTemplate` animation controllers that target
  `frame="PremiumIcon"`, and a `{$parent/PremiumIcon/@Visible}` binding placed before the frame it names. Nothing in this
  repo can fix or hide it, and no workaround is allowed (no dummy frame, no layout override). The deciding test is an
  A/B run in the owner's client: start the same test mission once from (1) a new empty editor map (File > New, Test
  Document) and (2) the delivered map. If only (2) shows the line, the map or its dependencies cause it and the next step
  is bisecting (remove custom data / dependencies); if both show it, it is the client's. Until this is run, do not tell the
  owner that the message is harmless and do not list it as fixed.
- **MapInfo playable bounds** (left, bottom, right, top) are in object coordinates with no flip or offset: on all 34
  Blizzard maps every unit lies at least 2 cells inside. Camera bounds are 0 on Blizzard maps (engine uses the
  playable bounds).
- **Minimap.tga** is 24 bpp with descriptor 0x20 (top-left origin), the playable area fitted and centred in a square;
  it is only the preview image.
