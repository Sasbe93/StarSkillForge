# StarSkillForge info: what this forge can do

A rough overview of the capabilities in this repository. Legend: ✅ mature · 🟡 basics only · ⏳ planned.

**AI-assisted:** you make the creative decisions and the agent helps with checks, technical work, reviews and fixes. **Creative:** the agent itself becomes creative and designs or writes the content. Capabilities that work both ways are listed in both parts.

The overview shows the parts chosen at installation (`feedback/forge-install.json`, `docs/install-options.md`); without that file it shows all parts.

## 1. AI-assisted

- ✅ **Ladder maps:** the agent checks ladder/melee maps that you design against measured terrain data (`docs/ladder-map-design.md`, `docs/terrain/`).
- 🟡 **Data-editor custom content and mods:** partly implemented. The agent edits custom units, instant abilities, effects, buffs, buttons, hotkeys and editor-composed models as you specify, and runs static checks on your mod projects (`docs/custom-content-notes.md`, `docs/api.md`); imports, target abilities, weapons, upgrades and requirements are not implemented yet, and editor loading is unverified.
- ✅ **Voice:** the agent turns dialogue you wrote into voiced lines with the Kokoro TTS model (`tools/lib/sc2forge/voice.py`).
- ✅ **Top-down render:** a top-down map render packed with every delivery (`tools/lib/sc2forge/render.py`, `tools/deliver.py`).
- 🟡 **Story:** the agent checks how your campaign mission delivers its story, based on one knowledge doc (`docs/knowledge/sc2-story-delivery.md`) and the related checks.
- 🟡 **Campaign and hero missions:** the agent checks campaign missions you design and helps build them with the mission library (`docs/knowledge/sc2-hero-missions.md`, `docs/knowledge/sc2-stealth-missions.md`).
- 🟡 **AI:** knowledge for checking campaign enemy AI in your missions (`docs/knowledge/sc2-campaign-ai.md`).
- ⏳ **Auto test maps:** not available yet.
- ✅ **Tech-tree data and scan:** tech-tree data (`data/techtrees.json`, `docs/knowledge/sc2-techtrees.md`) and tech-tree scan (`tools/scan_techtree.py`).
- ✅ **Feedback loop:** design feedback on your maps is reviewed and goes into rules and checks; sanitized, consent-gated error and playtest reports (`docs/feedback-loop.md`).

## 2. Creative

- ✅ **Ladder maps:** the agent designs and builds ladder/melee maps itself (`docs/ladder-map-design.md`, `docs/terrain/`).
- 🟡 **Data-editor custom content and mods:** partly implemented. The agent designs custom units, instant abilities, effects, buffs, buttons and editor-composed looks (`docs/custom-content-notes.md`, `docs/api.md`); imports, target abilities, weapons, upgrades and requirements are not implemented yet, and editor loading is unverified.
- ✅ **Voice:** the agent writes and voices the dialogue of its missions (`tools/lib/sc2forge/voice.py`).
- 🟡 **Story:** the agent writes the story delivery of its campaign missions, based on one knowledge doc (`docs/knowledge/sc2-story-delivery.md`).
- 🟡 **Campaign and hero missions:** the agent designs campaign missions and no-base hero missions, built with the mission library (`docs/knowledge/sc2-hero-missions.md`, `docs/knowledge/sc2-stealth-missions.md`).
- 🟡 **AI:** the agent designs campaign enemy AI for its missions, based on one knowledge doc (`docs/knowledge/sc2-campaign-ai.md`).
- 🟡 **Models:** model pipeline for new `.m3` models (image to 3D, Blender, m3studio export, bounds, checks, preview video; `skills/sc2-model-building/`, `tools/sc2model/`), custom looks for units and doodads (`skills/sc2-custom-models/`), and checking or converting models you supply.
- ⏳ **Tech-Tree-Maker:** optional companion app for drawing tech trees (editor, PDF, PNG and SVG export). Not bundled with this repository; installed only if chosen at installation.

All checks are static or structural unless a map was tested in the SC2 Editor or in game; static checks are not proof that a map works in game.
