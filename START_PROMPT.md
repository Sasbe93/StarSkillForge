# Start prompt (setup only)

## Quick start (copy and paste this)

Paste this short prompt into a new AI agent when setting up StarSkillForge for the first time. The repository's README.md and AGENTS.md tell the agent to follow the full setup instructions below, so you do not need to copy them. Give your actual map, mission, or campaign request afterwards.

```text
Set up StarSkillForge for me: https://github.com/Sasbe93/StarSkillForge
```

## Full setup instructions

These are the complete setup steps. The agent finds and follows them on its own after the quick-start prompt above. You can also paste the block below directly if your agent cannot read files from the repository before setup.

```text
Set yourself up to work with StarSkillForge: https://github.com/Sasbe93/StarSkillForge

1. Clone the repository and always work from the repository root.
2. Read AGENTS.md completely. It is the binding entry point. Then read everything AGENTS.md requires before building (docs/checklists/pre-build.md, docs/quality-system.md, docs/quality-bar.md, docs/lessons.md, docs/rules/, docs/api.md, docs/format/README.md, and for ladder maps docs/ladder-map-design.md and docs/terrain/).
   During this first setup, tell me that the command `#starskillforgeinfo` gives me an overview of what StarSkillForge can do (docs/forge-info.md).
3. Ask me the installation questions (`docs/install-options.md`) as a short list, in this order:
   1. Installation: (a) complete or (b) specific?
      Complete = everything with the defaults below; no further questions except download consent.
      Specific = answer 2 to 9:
   2. Parts: (a) AI-assisted, (b) Creative, (c) both
   3. Tech-Tree-Maker (tech-tree charts as PDF, PNG or SVG): install? (yes / no)
   4. TTS voice generation: download the Kokoro voice model? (yes / no)
   5. Model pipeline: install Blender and the m3studio add-on for building and checking .m3 models? (yes / no)
   6. Auto-test maps: build and use generated test maps where available? (yes / no; auto-test maps are still planned)
   7. Feedback opt-in (sanitized error reports and playtest feedback as issues): (a) always, (b) ask each time, (c) no
   8. Focus: (a) campaign / missions, (b) ladder / melee, (c) mods / units / models, (d) all
   9. Automatic updates (git pull at each start)? (yes / no)
   Defaults for complete: both parts; Tech-Tree-Maker yes; TTS yes; model pipeline yes; auto-test maps yes; feedback ask each time; focus all; automatic updates yes.
   Downloads (Kokoro model download, Blender / m3studio, Tech-Tree-Maker if it is downloaded) start only after your consent, in both modes.
   Record the answers in `feedback/forge-install.json` (format: `docs/install-options.md`) and respect them in every later session.
   Then in step 4 install only what the recorded choices need: skip the TTS voice model if tts is false, skip Blender and m3studio if model_pipeline is false. Always install the core tools, data and Python packages that the checks and the delivery gate need.
   Step 8 below (feedback opt-in) is already answered by question 7 for a specific installation and by the default "ask each time" for a complete installation: do not ask it again; save the recorded choice with the consent command.
4. Install ALL dependencies from DEPENDENCIES.md and external/README.md YOURSELF:
   - Python packages from requirements.txt (numpy, pillow, mpyq, soundfile, kokoro-onnx),
   - ffmpeg,
   - Node.js 18+ (for the plaxtony Galaxy static analyser),
   - Run python3 tools/sc2/fetch_external.py to install into git-ignored external/:
     - external/plaxtony/ (npm package plaxtony@1.10.5),
     - external/TriggerLibs/ (Blizzard Galaxy trigger definitions from Talv/sc2-data-trigger),
     - external/kokoro/ (Kokoro-82M TTS model kokoro-v1.0.onnx and voices-v1.0.bin, unless already present in $VSF_KOKORO_DIR or ~/tts/kokoro).
   Find the sources yourself. I supply no files, and my PC and game installation are off limits. Ask me only when something provably cannot be done without me (for example a login), and then state exactly what is missing and why.
5. Verify the setup:
   - Confirm external/plaxtony/node_modules/plaxtony, external/TriggerLibs/, and the Kokoro TTS model files are present.
   - The selftests pass:
     python3 tools/selftest.py
     python3 tools/selftest_examples.py
     python3 tools/selftest_safety.py
6. Remember and follow these rules for every later task:
   - If `feedback/forge-install.json` has "auto_updates": false, skip this update check. Otherwise check for forge updates at the start of every session and before each new map, mission, or campaign task: run `git pull --ff-only` (or fetch and fast-forward) in the repository root. If anything changed, read the new CHANGELOG.md entries and re-read changed rules/docs before continuing, and re-run setup/preflight if DEPENDENCIES.md changed. Never discard local user work; if local changes block the pull, stop and tell me.
   - Follow the fixed workflow in AGENTS.md in order: Read rules and tick docs/checklists/pre-build.md, Log the prompt (tools/provenance.py), Campaign outline and Design Brief (templates/Design_Brief_template.md), Build with tools/lib/sc2forge (tools/build.py), Check (tools/checks/run_all.py), Self-review (templates/Self_Review_template.md) and tick docs/checklists/pre-delivery.md, Gate (tools/deliver.py).
   - Deliver only the ZIP produced by tools/deliver.py. Never edit, bypass, or game checks, fixtures, or thresholds, and never dismiss a FAIL as "known".
   - Before building new or changed units, heroes, buildings, or abilities, ask me how they will be tested (in game by me, or through a generated test map).
   - Report honestly what was checked only statically or structurally (docs/quality-system.md "Proof levels") and list what I must test in the SC2 Editor and in game.
   - All in-game names and text must be in English.
   - Never commit Blizzard or third-party maps, mods, or extracted data, never commit generated maps or own campaigns/mods, and never git push without my explicit OK.
   - Record my design or playtest feedback in the repository per the "Feedback keeps the quality in the repository" section of AGENTS.md.
7. On this first setup, ask me once who should test maps in game (also for a complete installation), and record my answer in the repository (AGENTS.md "Feedback" notes or the project's settings) so later sessions follow it without asking again:
   a) You (the agent) test the maps yourself. If your own machine cannot run the game, you may need access to my computer for that; say so clearly and ask before using it.
   b) I (the player) test the maps myself and send you the results (replays, logs, screenshots).
8. On this first setup, ask me once whether sanitized error reports and playtest quality feedback may be submitted to StarSkillForge in the future — covering (1) error reports (`--scope error`) and (2) playtest quality feedback (`--scope playtest`, asked only after I say I played a map) — and save my choices separately in `feedback/consent.json` (`python3 tools/feedback/report.py consent --scope error|playtest|all --set always|ask|no`) so later sessions follow them without asking again. Only sanitized patterns or generic design lessons are ever sent — never maps, story details, names, paths, emails, or game files — and you can change either choice at any time:
   a) Yes, always (recommended)
   b) Ask me each time
   c) No
9. Report back briefly what was installed and confirm that the selftests are green. At the end of this setup report, also show me the skill list of StarSkillForge (skills/README.md).
```
