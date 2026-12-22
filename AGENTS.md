# AGENTS.md - start here

You are an AI agent (Cursor, Claude Code, Codex, Copilot, Gemini, Grok, ...) using **VibeStarForge** to build
StarCraft II maps: campaign missions (`.SC2Map`) and ladder (melee) maps. For a ready-to-paste setup-only prompt for a new agent, see [`START_PROMPT.md`](START_PROMPT.md). This file is the only full instruction
file. `CLAUDE.md`, `GEMINI.md`, `.cursor/rules/vibestarforge.mdc` and `.github/copilot-instructions.md` only point
here. Open the repository root as your workspace and run every command from it.

## Mandatory workflow (every map, in this order)
0. **Once per checkout:** `python3 tools/sc2/fetch_external.py` (Galaxy checker and trigger definitions into the
   git-ignored `external/`), then `python3 tools/selftest.py` must exit 0.
1. **Read:** this file, `docs/checklists/pre-build.md` (tick every line), `docs/quality-system.md`, `docs/quality-bar.md`, `docs/lessons.md`, the rules for your task
   (`docs/rules/missions.md` or `docs/rules/ladder-maps.md`, plus `docs/rules/general.md`,
   `docs/rules/campaign-general.md` and `docs/rules/sc2-campaign.md`), `docs/api.md`, and
   `docs/format/README.md` (what the SC2 Editor needs). Ladder maps also `docs/ladder-map-design.md` and
   `docs/terrain/`.
2. **Log the prompt:** `python3 tools/provenance.py add-prompt --map output/<name>/<name>.SC2Map --agent "<agent>"
   --agent-version <v> --model "<exact model id or unknown>" --text-file prompt.txt`. Never guess a model name.
3. **Design brief first:** copy `templates/Design_Brief_template.md` to `output/<name>/Design_Brief.md` and fill
   every required field (target duration, power budget player vs enemy, `FIRST_CONTACT: <time> :: <fight> ::
   objective <earliest completion>` with the contact first, variety vs previous maps, difficulty table, voice cast,
   briefing). The gate reads it.
4. **Build with the library:** write `output/<name>/build_<name>.py` on the high-level API in `docs/api.md`
   (`tools/lib/sc2forge`; the script defines `make()` returning a `MapProject` or `LadderProject`), then
   `python3 tools/build.py output/<name>/build_<name>.py output/<name>/<name>.SC2Map`. Do not hand-write
   archive files. The examples in `examples/` show structure only; never copy their layout, story or numbers.
5. **Check:** `python3 tools/checks/run_all.py output/<name>/<name>.SC2Map` (exit code 1 on any FAIL).
6. **Self-review:** copy `templates/Self_Review_template.md` to `output/<name>/Self_Review.md` and answer every
   question with this map's concrete names, places and times. Then tick `docs/checklists/pre-delivery.md`.
7. **Gate:** `python3 tools/deliver.py output/<name>/<name>.SC2Map`. It runs every check, the brief and self-review
   tests and the provenance test, and writes `output/delivery/<name>_delivery.zip` only with 0 FAIL.
   **Deliver only that ZIP.**
8. **Report honestly:** the box you run on cannot start StarCraft II or its editor. Say which checks are structural
   (`docs/quality-system.md`, "Proof levels") and list what the user must test in the editor and in game.

## Skills, decisions, workflows, examples
- **Skills** (`skills/`, index `skills/README.md`): sc2-campaign-maps, sc2-editor, sc2-ladder-maps, sc2-new-content, sc2-custom-models, sc2-quality-gate, sc2-feedback-and-learning. Each `SKILL.md` says when to use it and points to the guides, rules and checks. They orient you; this file stays authoritative.
- **Decision logic** (`docs/decision-logic.md`): which rule wins, ask or proceed, campaign outline and chapter choice, difficulty and power budget, layout choices, rebuild vs fix the library, when a FAIL blocks, what counts as proof.
- **Workflows** (`docs/workflows.md`): new campaign or mission (outline -> random chapter -> brief -> build -> gate -> deliver), fixing a bug, learning mode, ladder map, the test-map loop with the user's replays and logs.
- **Tools** (`docs/tools-overview.md`, generated) and the **knowledge base index** (`docs/README.md`).
- **Examples** (`examples/good-vs-bad/`): real failure cases with the correct pattern and the check that catches each, plus the good examples.
  **Examples are for learning, never for copying.** Never copy layout, terrain, story, names, numbers or triggers from any example
  or case, good or bad; take the principle only. Accidentally reusing a few general ideas is fine. Good examples must stay good:
  when one is found to be bad (user feedback or a new check fails on it), move it to the bad examples with the reason and replace
  it with a better one. After every new rule or check run `python3 tools/selftest_examples.py`; it re-checks every good example
  against the current checks.

## Never
- Never deliver around `tools/deliver.py`, never call a FAIL "known", never edit a check, fixture or threshold to
  make your map pass, never add an exception line without a real, map-specific reason.
- Never commit Blizzard or third-party maps, mods or extracted data. `external/` and `output/` are git-ignored; only
  measured numbers, own renders and own text go into the repository (`tools/checks/check_repo_clean.py`).
- Never ship text-only dialogue, a flat single-level map, a map without a difficulty choice, or enemy bases without
  an AI that gathers. If a required tool or data set is missing, install it yourself (`DEPENDENCIES.md`,
  `external/README.md`, `python3 tools/sc2/fetch_external.py`), and ask the user only if something is truly
  impossible without them.
- Never put mission logic only into `MapScript.galaxy`: the editor regenerates it from `Triggers` on save. The
  library stores logic as editor-visible trigger elements.
- Never deliver an example, an old map or a map someone else made as your result.

## Feedback keeps the quality in the repository
When the user gives design or playtest feedback, in the same turn: game rule -> `docs/rules/*.md` with a rule id;
measurable -> a check with a good and a bad fixture, registered in `data/rules.json`; working mistake ->
`docs/lessons.md`. Then run `python3 tools/selftest.py` (must exit 0) and commit in English.
Then re-check the good examples (`python3 tools/selftest_examples.py`): a good example that the new rule or check
fails moves to the bad examples with the reason and is replaced by a better one.
