# AGENTS.md - start here

**Asked to set up StarSkillForge?** If the user asks you to set up or install this repository (or this is your first session with it), first follow every step in [`START_PROMPT.md`](START_PROMPT.md), section "Full setup instructions", in order, and report back when done. The setup asks for the installation mode (complete or specific) and records the choices in `feedback/forge-install.json` (`docs/install-options.md`); respect them.

You are an AI agent (Cursor, Claude Code, Codex, Copilot, Gemini, Grok, ...) using **StarSkillForge** to build StarCraft II maps: campaign missions (`.SC2Map`) and ladder (melee) maps. For a short copy-paste setup prompt for a new agent (it points to the full setup steps in the same file), see [`START_PROMPT.md`](START_PROMPT.md). This file is the only full instruction file. `CLAUDE.md`, `GEMINI.md`, `.cursor/rules/starskillforge.mdc` and `.github/copilot-instructions.md` only point here. Open the repository root as your workspace and run every command from it.

**Forge info command:** when the user writes `#starskillforgeinfo`, answer with the capability overview (✅ mature / 🟡 basics only / ⏳ planned) in [`docs/forge-info.md`](docs/forge-info.md). Show only the installed parts and options recorded in `feedback/forge-install.json` (all, if the file is missing).


**Capability limits:** if your environment lacks a capability a feature needs (references, generation, viewing, research, a tool), tell the user the limitation and that it is not a forge defect; never silently downgrade quality. See `docs/quality-bar.md`.

## Changing this repository (mandatory for every agent, including those with push rights)
Every agent changing rules, checks, tools or docs must load and follow `skills/skillforge-updates/SKILL.md` before changing anything.

## Mandatory workflow (every map, in this order)
0. **Check for forge updates & setup:** skip this step if `feedback/forge-install.json` has `"auto_updates": false`. Otherwise, at the start of every session and before each new map, mission or campaign task, run `git pull --ff-only` (or `git fetch` and fast-forward) in the repository root. If anything changed, read the new `CHANGELOG.md` entries and re-read any changed rules or docs before continuing; re-run setup/preflight if `DEPENDENCIES.md` changed. Never discard local user work — if uncommitted or local changes block the pull, stop and tell the user. Once per checkout (and whenever `DEPENDENCIES.md` changes), run `python3 tools/sc2/fetch_external.py` (Galaxy checker and trigger definitions into the git-ignored `external/`), then `python3 tools/selftest.py` must exit 0.
1. **Read:** this file, `docs/checklists/pre-build.md` (tick every line), `docs/quality-system.md`, `docs/quality-bar.md`, `docs/lessons.md`, the rules for your task (`docs/rules/missions.md` or `docs/rules/ladder-maps.md`, plus `docs/rules/general.md`, `docs/rules/campaign-general.md` and `docs/rules/sc2-campaign.md`), `docs/api.md`, and `docs/format/README.md` (what the SC2 Editor needs). Ladder maps also `docs/ladder-map-design.md` and `docs/terrain/`.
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

## Before acting on any request (mandatory)
**Before any action, clarify an ambiguous request (GEN-CLARIFY-01):** if it is unclear which variant, map, mission, sketch, build, file or scope the user means, ask one focused question naming the plausible options, plus "your choice" where delegation is appropriate, and wait; record the answer as CLARIFIED_SCOPE. Decide ordinary design details yourself. **Before building a new map or mission, offer a sketch (GEN-SKETCH-01):** sketch first for approval, build directly, or "your choice". Record SKETCH_CHOICE; proceed without a sketch when the user declines or chooses direct build, and decide from layout risk without asking again when the user delegates. See docs/decision-logic.md, section 2.

## Idea feasibility briefing (every area)
Whenever the user proposes an idea or approach (for example "make the unit portrait from my video", "use a video as background", or any asset, terrain, trigger, model, sound, UI, campaign or tooling idea), **before building** tell the user plainly what the target game and its editor can and cannot do for it: hard limits, what works, what works only partly and with which trade-offs, and realistic alternatives. Then let the user choose. Rule and known-limits pointers: `GEN-FEASIBILITY-01` in `docs/rules/general.md`.

## Research before building an unfamiliar aspect
Before working in an area the agent has not done before (for example portrait cameras and frame aspect, sound/voice data wiring, a new file format, a funmap genre), first research how it is done correctly (stock game files and data, editor and format docs, community references, concrete values), design an own measurable comparison against the reference, and write the findings down as rules and checks before or while building; only then build, and state what is still untested. Rule: `GEN-RESEARCH-01` in `docs/rules/general.md`.

## Skills, decisions, workflows, examples
- **Skills** (`skills/`, index `skills/README.md`): sc2-campaign-maps, sc2-editor, sc2-ladder-maps, sc2-new-content, sc2-custom-models, sc2-quality-gate, sc2-feedback-and-learning, skillforge-updates. Each `SKILL.md` says when to use it and points to the guides, rules and checks. They orient you; this file stays authoritative.
- **Decision logic** (`docs/decision-logic.md`): which rule wins, ask or proceed, campaign outline and chapter choice, difficulty and power budget, layout choices, rebuild vs fix the library, when a FAIL blocks, what counts as proof.
- **Workflows** (`docs/workflows.md`): new campaign or mission (outline -> random chapter -> brief -> build -> gate -> deliver), fixing a bug, learning mode, ladder map, the test-map loop with the user's replays and logs.
- **Tools** (`docs/tools-overview.md`, generated) and the **knowledge base index** (`docs/README.md`).
- **Examples** (`examples/good-vs-bad/`): real failure cases with the correct pattern and the check that catches each, plus the good examples. **Examples are for learning, never for copying.** Never copy layout, terrain, story, names, numbers or triggers from any example or case, good or bad; take the principle only. Accidentally reusing a few general ideas is fine. Good examples must stay good: when one is found to be bad (user feedback or a new check fails on it), move it to the bad examples with the reason and replace it with a better one. After every new rule or check run `python3 tools/selftest_examples.py`; it re-checks every good example against the current checks.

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
**Confirmed-good feedback is feedback too:** when the user says something works (a playtest pass, a confirmed stage, a design that landed), build that into this forge in the same turn as a proven-good example, rule or check fixture - record what exactly was confirmed, in which form, and protect it with a known-good fixture beside the known-bad ones, so a later change cannot silently regress a confirmed-working behaviour. A confirmed pass is evidence with the same standing as a reported failure.

When the user gives design or playtest feedback, in the same turn: game rule -> `docs/rules/*.md` with a rule id;
measurable -> a check with a good and a bad fixture, registered in `data/rules.json`; working mistake ->
`docs/lessons.md`. Then run `python3 tools/selftest.py` (must exit 0) and commit in English.
Then re-check the good examples (`python3 tools/selftest_examples.py`): a good example that the new rule or check
fails moves to the bad examples with the reason and is replaced by a better one.

## Error feedback loop (mandatory when an error occurred)
Whenever any check failed or the player reported an error (for example, an editor compile error or a map that fails to start), handle the feedback step **right after the error is fixed** (while the benefit is concrete). See `docs/feedback-loop.md` and `docs/feedback-report.schema.json`.
1. Write one structured JSON report per finding into `feedback/inbox/` (git-ignored):
   `python3 tools/feedback/report.py add --check-id <id-or-player-report> --severity <map-does-not-start|blocker|error|warn> --message "<msg>" --root-cause "<cause>" --fix "<fix>" --pattern "<generic sentence>"`
   (Check runners also support opt-in emission: `python3 tools/checks/run_all.py output/<name>/<name>.SC2Map --emit-reports`.)
2. Sanitize and review the exact text that would leave the workspace with `tools/feedback/sanitize.py` / `python3 tools/feedback/report.py show <report.json>`.
3. Read `feedback/consent.json` (`python3 tools/feedback/report.py consent`).
   - If `no`: keep reports local only and do not submit.
   - If `ask` or `unset`: show the user the exact sanitized report text and ask with this fixed template (no dark patterns, honest wording):
     ```text
     An error occurred in this session (<short error label>). It cost roughly <time/effort> to diagnose and fix.
     With your report, the next user of StarSkillForge can get an automatic check or warning before hitting it.

     Exact report that would be sent (sanitized — no maps, paths, usernames, emails, or game data):
     ---
     <exact output of report.py show>
     ---

     May I submit this sanitized report as a GitHub issue to Sasbe93/StarSkillForge?
     - Yes (recommended) — submit this report now
     - No — keep it local only
     - Always allow — submit sanitized reports automatically in future sessions (saved in feedback/consent.json; you can change it any time)

     Optional: share a GitHub username if you want credit in CHANGELOG.md when this becomes a fix.
     ```
   - If `always`, or the user answered Yes / Always allow: check open issues first so nothing is filed twice — `python3 tools/feedback/submit.py <report.json>` does this automatically (exact signature match posts a sanitized occurrence comment on the existing open issue instead of creating a duplicate; similar open issues pause and require `--comment-on <N>` or `--distinct "<one-line reason>"`; add `--approved-once` for a single Yes; if `gh` is unavailable it prints a prefilled URL or comment text). If the user chose Always allow, save it with `python3 tools/feedback/report.py consent --set always`.
4. **Never submit without consent.** Never bypass sanitization.
5. **A session report is not complete** until this step is done (or it explicitly notes that no errors occurred).

### Feedback quality & anti-poisoning rules (required before submitting)
Only submit **genuinely considered** error or playtest feedback:
- **Concrete evidence & rationale**: include `--evidence` (what was observed, where, reproducible symptom or check output), `--rationale` (why this is a real defect/lesson rather than personal taste or a one-map quirk), and `--scope` (which mission types/contexts it applies to).
- **Preserve mission variety (no "Schema F")**: missions must stay varied (escort, defense, timed, stealth, base building, hero/commando, survival, and siege/assault). Never propose one-template-fits-all rules or ban legitimate mission styles; deliberate design exceptions justified in a Design Note are legitimate.
- **No check weakening or harmful gameplay changes**: never submit feedback asking to remove/weaken checks, lower thresholds, downgrade `FAIL` to `WARN`, or trivialize difficulty. `tools/feedback/triage_check.py` screens reports locally before `submit.py` runs.

## Playtest quality feedback (only after the user played a map)
**Never ask if the user did not say they played or tested a map.** Only after a playthrough reported by the user, capture generic design lessons (fun, too hard/easy, confusing, broken, pacing, balance — e.g. "first wave arrived before the player could build defenses"), never map names, story, or personal data.
1. Write a sanitized report: `python3 tools/feedback/report.py add --report-type playtest-feedback --category <fun|difficulty|pacing|balance|clarity|broken|other> --severity <map-does-not-start|blocker|error|warn> --message "<summary>" --pattern "<generic design lesson>"` (review exact text with `report.py show`).
2. Check `playtest_consent` in `feedback/consent.json` (kept separate from error-report `consent`). If `no`, keep local only. If `ask` or `unset`, show the exact sanitized report and ask with this fixed template:
   ```text
   Thanks for playtesting. With your sanitized feedback, the next map built with StarSkillForge can avoid this issue or keep what worked.
   Exact report that would be sent (sanitized — no map names, story, personal data, paths, or game files):
   ---
   <exact output of report.py show>
   ---
   May I submit this as a `quality-feedback` GitHub issue to Sasbe93/StarSkillForge?
   - Yes (recommended) — submit this report now
   - No — keep it local only
   - Always allow — save `playtest_consent: "always"` in feedback/consent.json (reversible any time)
   Optional: share a GitHub username for CHANGELOG.md credit.
   ```
3. If `always`, or user answered Yes / Always allow, run `python3 tools/feedback/submit.py <report.json>` (`--approved-once` for a single Yes; save Always allow via `report.py consent --scope playtest --set always`). It checks open `quality-feedback` issues first and comments on an existing match (`--comment-on <N>`) instead of filing duplicates (or requires `--distinct "<reason>"` if similar candidates exist). **Never submit without consent.**
