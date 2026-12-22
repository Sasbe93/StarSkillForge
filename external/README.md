# external/ (git-ignored)

Third-party files the tools need but that must never be committed. Fetch them automatically with
`python3 tools/sc2/fetch_external.py` (see `DEPENDENCIES.md`):

- `external/TriggerLibs/` - Blizzard's Galaxy trigger libraries (`natives.galaxy`, `NativeLib`, `AI.galaxy`) from
  `https://github.com/Talv/sc2-data-trigger` (sparse-checked-out by `fetch_external.py`). Used by the script check to know which functions exist.
- `external/plaxtony/` - Talv's Galaxy static analyser (npm package `plaxtony@1.10.5`, MIT; installed by `fetch_external.py`).
- `external/kokoro/` (or `$VSF_KOKORO_DIR` / `~/tts/kokoro`) - Kokoro-82M TTS model files (Apache-2.0) for voice lines:
  `https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx` and
  `https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin` (fetched by `fetch_external.py`).
- `external/stormlib/` - StormLib shared library (optional, for MPQ v4 / format 3 archives and reading Blizzard maps):
  build from `https://github.com/ladislav-zezula/StormLib` and place `libstorm.so` here (or set `VSF_STORMLIB`).
- `external/maps/` - Blizzard ladder maps for local study only (optional; map packs from `https://github.com/Blizzard/s2client-proto`).
  Measured numbers go into `data/`, never the maps.
