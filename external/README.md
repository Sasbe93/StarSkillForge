# external/ (git-ignored)

Third-party files the tools need but that must never be committed. Fetch them with
`python3 tools/sc2/fetch_external.py` (see DEPENDENCIES.md):

- `external/sc2-data-trigger/` - Blizzard's Galaxy trigger libraries (natives.galaxy, NativeLib, AI.galaxy) from
  https://github.com/Talv/sc2-data-trigger. Used by the script check to know which functions exist.
- `external/plaxtony/` - Talv's Galaxy static analyser (npm package `plaxtony`, MIT).
- `external/stormlib/` - StormLib shared library (optional, for MPQ v4 archives and reading Blizzard maps).
- `external/kokoro/` - Kokoro TTS model files (kokoro-v1.0.onnx, voices-v1.0.bin) for voice lines.
- `external/maps/` - Blizzard ladder maps for local study only (s2client-proto map packs). Measured numbers go into
  `data/`, never the maps.
