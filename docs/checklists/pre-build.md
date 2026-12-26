# Pre-build checklist

Tick every line before you build a map. Each line points to the rule docs in `docs/rules/`.

- [ ] I read `AGENTS.md`, `docs/quality-bar.md`, `docs/rules/general.md` and the StarCraft II rule files.
- [ ] I build only what was asked; any extra idea goes into the report as a proposal (GEN-BUILD-ONLY-WHAT-WAS-ASKED).
- [ ] The design brief exists from `templates/Design_Brief_template.md` (saved as `output/<name>/Design_Brief.md`) with TARGET_DURATION, POWER_BUDGET, FIRST_CONTACT and
      VARIETY filled with concrete values of this map.
- [ ] The enemy is clearly stronger than the player and owns more than one base or outpost (GEN-ENEMY-HAS-OUTPOSTS).
- [ ] The first fight comes before the main objective can be done (GEN-FIRST-CONTACT-BEFORE-COMPLETION).
- [ ] Characters have traits, goals and flaws; a recurring antagonist where the campaign has one.
- [ ] Terrain plan: several height levels with ramps, varied organic edges, landmarks, no large empty areas, a tileset
      that differs from the previous mission.
- [ ] Every objective, timer, hazard and special building is introduced in the story before the player meets it.
- [ ] Voice lines are planned for every spoken line, with delivery notes; dialogue never overlaps.
- [ ] Difficulty levels are planned with concrete wave sizes per level; the hardest level is winnable.
- [ ] Things that exist in the world are pre-placed; only arrivals are spawned, from a visible source.
- [ ] The prompt is logged in the provenance record before the first build.
- [ ] Design brief includes concrete `SYSTEM_VALUE`, `RESCUE_BUDGET`, `CHOICE_INTEGRITY`, and `MAIN_BASE_RESERVE` lines (`design_brief`).
- [ ] Enemy air and cloaked/burrowed classes have reachable player answers, and no resources or structures overlap.
- [ ] If building or testing a custom portrait model, review `docs/knowledge/sc2-portrait-models.md` (`GEN-PORTRAIT-01`..`13`), including camera framing zoomed in on the face like stock unit portraits, for example the Hydralisk (the head fills most of the tall frame, the face readable in a slight half-profile, not a wide head-and-torso shot, not over-cropped, and no empty headroom Portrait look rules: normal maps with readable macro forms (macro/micro ratio >= 0.45, `GEN-PORTRAIT-21`), envi reflection plus envi mask with Fresnel for wet skin (`GEN-PORTRAIT-22`), material flags 0x4 unfogged, 0x8 two_sided, 0x10 unshaded (`GEN-PORTRAIT-23`), additive emissive eyes (`GEN-PORTRAIT-24`), triangles and UV space focused on the head/bust with >80% UV fill (`GEN-PORTRAIT-25`), no baked internal lights and a varied palette (`GEN-PORTRAIT-26`), idle loops of 3-6 s with clearly visible motion (`GEN-PORTRAIT-27`), and the engine limits (Blinn-Phong style shader, no PBR, no subsurface scattering; `GEN-PORTRAIT-28`); the eyes sit at about 0.40-0.45 of the frame height (`GEN-PORTRAIT-08`).: the head reaches the top edge like stock portraits, at most about 5% of the frame height empty above it) and keeping the accepted look in technical fix passes, size budget, and test-map setup (preview image, no auto-select, big visible labels); plan no team colour in the portrait (no opaque `ARGB` diffuse, `GEN-PORTRAIT-03`).
- [ ] Every idea or approach the user proposed got a feasibility briefing before building: hard limits, what works, partial options with trade-offs, realistic alternatives; the user chose when it was not fully supported (GEN-FEASIBILITY-01, "Known limits" pointers in `docs/rules/general.md`).
- [ ] Every area the agent has not done before (for example portrait cameras and frame aspect, sound/voice data wiring, a new file format, a funmap genre) was researched before building: stock files and data, editor and format docs and community references inspected and concrete values noted; an own comparison against the reference designed; findings written as rules and checks before or while building; only then built, with unverified engine behaviour stated as untested (GEN-RESEARCH-01).
- [ ] Custom unit sounds are planned so every `CSound` parent resolves to a mod or stock `CSound`: What, Yes and Attack sounds use `Voice` (or a stock race ack parent), Ready, Pissed and Death use `Ready`, `Pissed` and `Death`; What, Yes and Attack are slot names, not parents. Each speaking custom unit actor gets SoundArray entries for What, Yes, Attack, Ready and Pissed plus a DeathArray SoundLink, and every sound file is shipped with the exact path case (GEN-MOD-18).
