# Pre-delivery checklist

Tick every line before you hand a map over. The gate checks some lines itself; the rest is your judgement.

- [ ] `python3 tools/deliver.py output/<name>/<name>.SC2Map` ends with 0 FAIL. Deliver only the ZIP it writes, and never edit a check to pass.
- [ ] `python3 tools/selftest.py` exits 0 if you changed a rule or check (the gate runs `rules_traceability` itself).
- [ ] I played the opening in my head: nothing is done before the first fight, nobody stands
      idle, the start is not dark.
- [ ] I tested every instance of every scripted mechanic, every difficulty, and every choice branch, statically or in
      simulation, and I wrote down which.
- [ ] Every voice line plays real speech (the voice-audio check passed) and no line is cut off by a cinematic.
- [ ] Quests finish before cinematics, never during one; quest text reveals no reward and no boss mechanic.
- [ ] I looked at the top-down preview: no square patches, no straight shorelines, no empty quarter, no repeated
      doodad clusters, edges look like landscape.
- [ ] I cannot open the SC2 Editor here: `TEST_IN_EDITOR.txt` in the ZIP tells the user what to check, and my report says so.
- [ ] `output/<name>/Self_Review.md` answers every question with concrete names, places and times of this map, and admits no shortcut.
- [ ] My report says honestly what was not tested in game.
- [ ] `colocated_placements`, `enemy_answers`, and `dead_pauses` pass.
- [ ] Self-review questions 11-14 answer faction logic, survive/lock reasons, the first 60 s after each phase transition, and signalling of non-obvious mechanics.
- [ ] If shipping a custom portrait model, `python3 tools/sc2model/portrait_check.py <Portrait>.m3` exits 0 (or every WARN is explained and none is ignored; an opaque `ARGB` diffuse is a FAIL, `GEN-PORTRAIT-03`), any statement that the portrait has or lacks team colour is based on this build's own file, comparison images show the real stock reference (never embedded) with an honest verdict, the portrait test map follows `GEN-PORTRAIT-10`, and a close-up mouth crop in several idle frames was compared with the stock reference so teeth are anchored in a jaw/gum line, in rows, and lit like the mouth, with any mouth defect named and the verdict covering eyes, mouth/teeth, head silhouette, and framing centre (`GEN-PORTRAIT-12`, manual review); the framing matches stock portraits and the user's reference (head and upper torso visible, head centred horizontally in the upper third/half, whole head silhouette inside the frame, background still readable, `GEN-PORTRAIT-08`), and the result was compared against the original user reference AND the last accepted version so a technical fix pass did not drift from the accepted look, with any regression (framing, background, mouth, skin colour/material) named (`GEN-PORTRAIT-13`, manual review).
- [ ] If a portrait, model, or other asset was rebuilt from a raw or earlier source, every previously accepted fix was re-applied and verified: the new build was diffed field by field against the last accepted version (cameras, bones and orientation, sequences and loop flags, materials, team colour), and any fix the rebuild lost was restored (`GEN-PORTRAIT-14`). For portrait models, `portrait_check.py` reports no camera-direction WARN (camera bone -Z axis points at the model, `GEN-PORTRAIT-08`), no zero `SEQS` bounding spheres (`GEN-PORTRAIT-15`), no invalid textured `layer_emis1` `AnimRef` ids (`GEN-PORTRAIT-17`), and every WARN from `GEN-PORTRAIT-16`..`20` (region bone lookups, v29+ textured `layer_emis1`, empty diffuse `entries = 0`, zero `uv_triplanar_scale`, missing camera bone `STC` tracks, >10 % clipping, oversized textures) is resolved or explained.
- [ ] For a mod or unit test map, `python3 tools/checks/check_mod.py <mod>` (with `--map <test map>`) reports no `GEN-MOD-18` FAIL: every `CSound` parent resolves, every custom unit actor sound link points at an existing `CSound`, every sound file is present with the exact path case; run it with `--stock-data <local SoundData.xml or extracted game data folder>` so unknown parents FAIL instead of only WARN, and resolve every `GEN-MOD-18` WARN before delivery; a speaking unit's test map includes its voice entries, links and files. Audibility is confirmed only in game (GEN-MOD-18).
