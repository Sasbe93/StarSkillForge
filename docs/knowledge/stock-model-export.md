# Exporting stock models without a game installation

Reimported-composed/optimized custom models (GEN-ASK-MODEL-SOURCE,
MIS-CUSTOM-07) start from exported stock geometry. A local StarCraft II
installation is **not** required: the game data lives in a CASC storage that
Blizzard's CDN serves to any TACT client, and open-source CASC readers can
open that storage online and extract single files.

## Route (verified)

1. Build or install a CASC reader with online-storage support, e.g.
   [CascLib](https://github.com/ladislav-zezula/CascLib) (MIT, C/C++, Linux
   CMake build) or a binding/CLI on top of it. CascView/CASCExplorer are the
   GUI equivalents on Windows.
2. Open the **online storage** for TACT product code `s2` (StarCraft II
   retail; product codes: wowdev.wiki/TACT). With CascLib:
   `CascOpenOnlineStorage("<cache-dir>*s2*<region>", locale, &storage)` —
   note the parameter separator is `*`, and an optional custom CDN URL can be
   inserted: `"<cache-dir>*<cdn-url>*s2*<region>"`. The library downloads
   `versions`/`cdns`, build/CDN configs, encoding, root and archive indexes
   into the cache dir, then fetches archive data on demand. First open
   downloads tens of MB of indexes; extracting a model pulls its archive
   (range requests where the server honours them).
3. Enumerate and extract by path mask, e.g.
   `mods\liberty.sc2mod\base.sc2assets\assets\buildings\zerg\greaterspire\greaterspire.m3`
   plus its textures
   (`assets\textures\greaterspire_diffuse.dds`, `_normal`, `_specular`).
   Models are `.m3` (animations may also live in `.m3a`), textures `.dds`.
4. Import the `.m3` into Blender with m3studio (or m3addon on old Blender),
   combine fragments of several exported models / improve the exported model,
   judge faction-likeness against the stock originals in a Blender preview,
   audit animations by role (unit idle/movement/attack; structure idle,
   attack if attacking, work if researching/producing), and export the
   result as an own `.m3` model file shipped in the map.
5. Material texture references inside the exported model use **forward
   slashes** (`Assets/Textures/<name>.dds`, as stock models do) and every
   referenced texture ships in the map archive at exactly that path, or is
   declared `STOCK_TEXTURE: <path>` in the brief. Backslash references and
   unshipped textures render untextured/team-colour in game
   (`imported_unit_models` FAILs both).

Environment notes: CascLib speaks plain HTTP to the patch/CDN hosts and does
not read proxy environment variables; behind an HTTP proxy, point its custom
CDN URL at a local forwarder that proxies requests (and rewrites the `cdns`
hosts to itself), or use a reader with proxy support. Its HTTP parser
expects an `HTTP/1.1 200 OK` response. Keep the cache outside the repository
and outside small tmpfs mounts — archive downloads are hundreds of MB.

## Licence limits

Extracted stock models/textures are Blizzard assets. Use them locally as
fragment/optimization material for a custom model in a map for the game;
never commit extracted stock files, never redistribute them as a model pack,
and do not ship an unmodified stock model as "custom content". The
repository and its checks only ever contain own text, numbers and renders.
Third-party models published on the web are a separate model source and need
their licence and credits recorded.

## Warcraft III equivalent

Same route with TACT product code `w3`: online CASC storage, models under
`war3.w3mod` (`.mdx`, textures `.blp`/`.dds`), import into Blender with an
MDX addon or Retera's Model Studio, combine/optimize fragments, export own
`.mdx`, register imports in `war3map.imp`. See WarSkillForge
`docs/knowledge/stock-model-export.md`.
