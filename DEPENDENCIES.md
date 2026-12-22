# Dependencies

- Python 3.10+ with `pip install -r requirements.txt` (numpy, pillow, mpyq, soundfile, kokoro-onnx).
- `ffmpeg` (voice lines are converted to Ogg Vorbis).
- Node.js 18+ (Galaxy script check with plaxtony).
- `python3 tools/sc2/fetch_external.py` fetches into git-ignored `external/`: Blizzard trigger libraries
  (Talv/sc2-data-trigger), plaxtony (npm), the Kokoro TTS model. Optional: a StormLib shared library at
  `external/stormlib/libstorm.so` (or set `VSF_STORMLIB`) for the ladder-map archive format and for reading Blizzard
  maps; without it the library writes a plain MPQ v1 archive.
- Blizzard ladder maps for measuring (optional, local only): s2client-proto map packs into `external/maps/`.

If a dependency is missing, install it yourself using the sources above (`python3 tools/sc2/fetch_external.py`);
ask the user only if something is truly impossible without them. The tools never fall back to text-only dialogue or
flat terrain.
