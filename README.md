# StarSkillForge

**Asked to set up StarSkillForge?** If the user asks you to set up or install this repository (or this is your first session with it), first follow every step in [`START_PROMPT.md`](START_PROMPT.md), section "Full setup instructions", in order, and report back when done.

**StarSkillForge** is an **agentic AI toolkit and AI framework for StarCraft II modding**. It equips AI coding agents
(Claude Code, Cursor, Codex, Copilot, Gemini, and others) with skills, design rules, measured terrain/format knowledge,
a map-writing library (`sc2forge`), Galaxy/map checkers, and a delivery gate to build and verify custom maps
(`.SC2Map`), campaign missions, ladder/melee maps, and custom data/mods for the **StarCraft II Galaxy Editor**.
Sister projects: [WarSkillForge](https://github.com/Sasbe93/WarSkillForge) (Warcraft III) and [BroodSkillForge](https://github.com/Sasbe93/BroodSkillForge) (StarCraft: Brood War).

**Agents: start with [`AGENTS.md`](AGENTS.md)** (short copy-paste setup prompt for new agents, pointing to the full setup steps: [`START_PROMPT.md`](START_PROMPT.md)).

Every agent changing rules, checks, tools or docs must load and follow `skills/skillforge-updates/SKILL.md` before changing anything.

**What can this forge do?** Write `#starskillforgeinfo` to your agent to get a rough overview of its capabilities ([`docs/forge-info.md`](docs/forge-info.md)).

**Keep the forge up to date:** agents should run `git pull --ff-only` at the start of every session and before each new map, mission or campaign task, read new `CHANGELOG.md` entries and changed rules/docs if anything updated, re-run setup/preflight if `DEPENDENCIES.md` changed, and stop and tell the user if local changes block the pull (never discard local user work).

| Path | Contents |
|---|---|
| `AGENTS.md` | Mandatory workflow for every agent |
| `docs/quality-system.md` | Every known cause of weak agent maps and how this repository blocks it |
| `docs/rules/` | Rules with ids; `data/rules.json` maps each to its check |
| `docs/format/` | What the SC2 Editor expects in a map archive (measured on editor-saved maps) |
| `docs/terrain/`, `docs/ladder-map-design.md` | Measured terrain and layout numbers from Blizzard ladder maps, own renders |
| `docs/api.md` | High-level library API |
| `tools/lib/sc2forge/` | Library: archive, terrain with cliffs and ramps, objects, triggers, AI, voice, difficulty |
| `tools/checks/` | Checks (`run_all.py`), each with good and bad fixtures in `tests/fixtures/` |
| `tools/deliver.py` | The only delivery path; refuses on any FAIL |
| `examples/` | Structure-only examples (never copy their design) |

The tools run without StarCraft II. That also means nothing here proves a map works in the editor or in game; see
"Proof levels" in `docs/quality-system.md`.

No Blizzard files are included. StarCraft II is a trademark of Blizzard Entertainment. MIT license.

## Error feedback loop
Sanitized, consent-gated error reports and playtest quality feedback flow from checks and user-reported playthroughs back into rules, checks, and regression fixtures (with manual maintainer merges): see [`docs/feedback-loop.md`](docs/feedback-loop.md), [`docs/fix-agent-prompt.md`](docs/fix-agent-prompt.md), and `tools/feedback/`.
