# VibeStarForge info: what this forge can do

A rough overview of the capabilities in this repository. Legend: ✅ mature · 🟡 basics only · ⏳ planned.

- ✅ **Ladder maps:** ladder/melee map design and building with measured terrain data (`docs/ladder-map-design.md`, `docs/terrain/`).
- 🟡 **Data-editor custom content and mods:** partly implemented. Custom units, instant abilities, effects, buffs, buttons, hotkeys and editor-composed models, plus mod projects and their static checks (`docs/custom-content-notes.md`, `docs/api.md`); imports, target abilities, weapons, upgrades and requirements are not implemented yet, and editor loading is unverified.
- ✅ **Voice:** voiced dialogue with the Kokoro TTS model (`tools/lib/sc2forge/voice.py`).
- ✅ **Top-down render:** a top-down map render packed with every delivery (`tools/lib/sc2forge/render.py`, `tools/deliver.py`).
- 🟡 **Story:** one knowledge doc on how campaign missions deliver their story (`docs/knowledge/sc2-story-delivery.md`) and the related checks.
- 🟡 **Campaign and hero missions:** campaign missions are built with the mission library; knowledge docs cover campaign and no-base hero missions (`docs/knowledge/sc2-hero-missions.md`, `docs/knowledge/sc2-stealth-missions.md`).
- 🟡 **Models:** knowledge + pipeline (see skills/sc2-model-building).
- 🟡 **AI:** one knowledge doc on Blizzard campaign enemy AI (`docs/knowledge/sc2-campaign-ai.md`).
- ⏳ **Auto test maps:** not available yet.
- ✅ **Tech-tree data and scan:** tech-tree data (`data/techtrees.json`, `docs/knowledge/sc2-techtrees.md`) and tech-tree scan (`tools/scan_techtree.py`).
- ✅ **Feedback loop:** design feedback goes into rules and checks; sanitized, consent-gated error and playtest reports (`docs/feedback-loop.md`).

All checks are static or structural unless a map was tested in the SC2 Editor or in game; static checks are not proof that a map works in game.
