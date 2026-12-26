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
- [ ] If shipping a custom portrait model, `python3 tools/sc2model/portrait_check.py <Portrait>.m3` exits 0 (or every WARN is explained), comparison images show the real stock reference (never embedded) with an honest verdict, the portrait test map follows `GEN-PORTRAIT-10`, and a close-up mouth crop in several idle frames was compared with the stock reference so teeth are anchored in a jaw/gum line, in rows, and lit like the mouth, with any mouth defect named and the verdict covering eyes, mouth/teeth, head silhouette, and framing centre (`GEN-PORTRAIT-12`, manual review).
