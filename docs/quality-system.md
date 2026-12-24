# Quality system

StarSkillForge is the third forge after WarSkillForge (Warcraft III) and BroodSkillForge (Brood War). Agents using the
first two still delivered maps below the bar. This file lists every known cause and how this repository handles it
from day one. Each handling is enforced by a file or check named here; `tools/selftest.py` verifies that the
enforcement itself works.

| # | Cause seen in the other forges | Handling in StarSkillForge | Enforced by |
|---|---|---|---|
| 1 | Agents never found or never read the entry file | One short `AGENTS.md` at the root with a numbered mandatory workflow; `CLAUDE.md` and `GEMINI.md` import it; `.cursor/rules/starskillforge.mdc` (alwaysApply) and `.github/copilot-instructions.md` point to it. Pointer files hold no rules. | `tools/selftest.py` (agent setup test) |
| 2 | A check runner exited 0 although checks failed | Every runner (`tools/checks/run_all.py`, `tools/deliver.py`, `tools/selftest.py`) exits 1 on any FAIL or crash; a crash of a check counts as FAIL. `tools/deliver.py` is the only delivery path; it packs the ZIP only with 0 FAIL. | `tools/selftest.py` runs the runner on a known-bad map and requires exit code 1, and on a known-good map and requires 0 |
| 3 | Agents copied a weak or failing example | Every file in `examples/` is marked "structure only - do not copy design" in its header, there are several examples that differ in genre, layout and tileset, and each example must pass all checks itself. The gate refuses a map whose layout or text matches an example. | `tools/selftest.py` (examples pass), check `not_example` |
| 4 | Rules lived only in private agent memory or only inside a check | Every rule is written in `docs/rules/*.md` with an id; `data/rules.json` maps each id to its check or marks it `manual` with a reason. A documented rule without a check or `manual` marking fails; a check not linked to a rule fails. | check `rules_traceability` (repository scope: `tools/checks/check_repo_clean.py`, the gate and `tools/selftest.py`) |
| 5 | Agents gamed metrics | Anti-gaming checks, each with fixtures: exception lines (`*_OK:`) need a specific reason and are capped; triggers without actions or never enabled count as dummy triggers; waves that repeat the same composition or fire after victory count as padding; provenance model names must be exact ids or `unknown`, never placeholders; voice audio must not be silent, a tone, a duplicate or too short for its text. | checks `exceptions`, `dummy_triggers`, `wave_padding`, `provenance`, `voice`; known-bad fixtures in `tools/selftest.py` |
| 6 | Briefing, voice, terrain quality and difficulty were never required | All four are required and checked: an opening briefing (transmissions plus objectives), a voice file for every subtitle line, terrain metrics taken from measured Blizzard ladder maps (cliff levels, largest-level share, ramps, height variation, doodad density), and a four-level difficulty choice (Easy, Normal, Hard, Brutal) that changes the game. | checks `briefing`, `voice`, `terrain_quality`, `difficulty` |
| 7 | Generators were hard to use, so agents worked around them | One high-level API (`docs/api.md`, `tools/lib/sc2forge/mission.py` and `ladder.py`) with one-command builds (`python3 tools/build.py SCRIPT`). Base templates, cliffs, ramps, resources, AI, voice and the difficulty dialog are single calls. | Examples are written only on that API |
| 8 | Missions were too easy and repetitive | The design brief requires `TARGET_DURATION`, `POWER_BUDGET` (player vs enemy at start and at minute 10), `FIRST_CONTACT: <time> :: <fight> :: objective <earliest completion time>` (the contact must come first), and `VARIETY` naming the main and side objective patterns of the previous two maps, which must differ. | check `design_brief` (uses the shared forge gate `tools/lib/sc2forge/shared/design_brief.py`) |
| 9 | Self-reviews were skipped or admitted shortcuts | A self-review file is mandatory before the gate. It must answer every question with names from this map. The gate rejects missing, placeholder, generic or copied answers, and answers that admit padding, metric shortcuts or "to pass the check". | check `self_review` |
| 10 | Nobody could tell who or what made a map | Provenance record: every prompt (count and text, or a hash if redacted), tool version, agent, agent version, exact model id; human edits are kept in a separate list. The gate fails without a record or with an unrecorded human edit. | `tools/provenance.py`, check `provenance` |
| 11 | Third-party files in the repository | Blizzard maps, mods and extracted data stay in git-ignored `external/`. Only measured numbers, own renders and own text are committed. | `.gitignore`, check `repo_clean` |
| 12 | Private working notes leaked into public files | Agent-private lessons stay in the agent's own skill store; `docs/lessons.md` holds only public, map-level lessons. | Review rule (manual) |

## Where things live
- All checks: `tools/checks/checks.py` (one registry; each check names its rules and proof level). Runner:
  `tools/checks/run_all.py` (`--map-only` while building). Galaxy type check: `tools/checks/galaxy/gcheck.js`.
- Rule table: `data/rules.json` (every rule id: checks, or `manual` with a reason; `partial` notes what a check misses).
- Rule documents: `docs/rules/general.md`, `missions.md`, `ladder-maps.md` (SC2 rules with numbered ids) and
  `campaign-general.md`, `sc2-campaign.md` (rules exported from the maintainer's experience across WC3, BW and SC2,
  named ids). Checklists: `docs/checklists/pre-build.md`, `pre-delivery.md`.
- Shared forge gates reused here: `tools/lib/sc2forge/shared/design_brief.py`, `voice_audio.py`.
- Self-test of the system itself: `tools/selftest.py` (known-good fixture, one known-bad mutation per map check,
  delivery fixtures, runner exit codes, examples, repository checks). Fixtures are generated; no map is committed.
- Third-party tools for checking: `python3 tools/sc2/fetch_external.py` (git-ignored `external/`).

## Proof levels
The build box cannot run StarCraft II or the SC2 Editor. Every check states its proof level:
- **structural**: reads the archive and compares it with what editor-saved Blizzard maps contain. It cannot prove
  the editor or the game accepts the map.
- **static**: analyses script, layout or audio without running the game (for example the Galaxy check with
  Blizzard's function definitions, path distances on the walkable grid).
- **in-game / in-editor**: only the user can do this. `tools/deliver.py` writes `TEST_IN_EDITOR.txt` into the ZIP
  with the exact steps.
No report may call a structural or static pass "works in the editor" or "works in game".
