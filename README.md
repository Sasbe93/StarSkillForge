# VibeStarForge

**Asked to set up VibeStarForge?** If the user asks you to set up or install this repository (or this is your first session with it), first follow every step in [`START_PROMPT.md`](START_PROMPT.md), section "Full setup instructions", in order, and report back when done.

Skills, rules, measured knowledge, a map-writing library and delivery checks that let AI agents build
**StarCraft II** maps (campaign missions and ladder maps) to a human playtester's quality bar.
Sister projects: VibeWarForge (Warcraft III) and VibeBroodForge (StarCraft: Brood War).

**Agents: start with [`AGENTS.md`](AGENTS.md)** (short copy-paste setup prompt for new agents, pointing to the full setup steps: [`START_PROMPT.md`](START_PROMPT.md)).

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
