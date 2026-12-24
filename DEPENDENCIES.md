# Dependencies

- Python 3.10+ with `pip install -r requirements.txt` (numpy, pillow, mpyq, soundfile, kokoro-onnx).
- `ffmpeg` (voice lines are converted to Ogg Vorbis).
- Node.js 18+ (Galaxy script check with plaxtony).
- `python3 tools/sc2/fetch_external.py` fetches into git-ignored `external/`: Blizzard trigger libraries
  (Talv/sc2-data-trigger), plaxtony (npm), the Kokoro TTS model. Optional: a StormLib shared library at
  `external/stormlib/libstorm.so` (or set `VSF_STORMLIB`) for the ladder-map archive format and for reading Blizzard
  maps; without it the library writes a plain MPQ v1 archive.
- Blizzard ladder maps for measuring (optional, local only): s2client-proto map packs into `external/maps/`.

Optional, only for building and checking StarCraft II `.m3` models (`tools/sc2model/`, `skills/sc2-model-building/SKILL.md`):
- Blender 4.2 LTS (https://www.blender.org/download/lts/4-2/). On headless Linux run it under `xvfb-run -a` (package `xvfb`), because m3studio does not load in plain background mode.
- The m3studio Blender add-on (GPL-2.0, https://github.com/Solstice245/m3studio): install the release ZIP in Blender under Edit > Preferences > Add-ons > Install and enable it, or unpack it so that `io_m3.py` is in the add-on folder. Alternatively point `M3STUDIO_DIR` or `--m3studio` at the folder with `io_m3.py`. It is not included in this repository.
- `ffmpeg`/`ffprobe` on PATH (also used for voice lines) for the preview video.
- numpy and Pillow from `requirements.txt` (facing and visibility check).

If a dependency is missing, install it yourself using the sources above (`python3 tools/sc2/fetch_external.py`);
ask the user only if something is truly impossible without them. The tools never fall back to text-only dialogue or
flat terrain.
