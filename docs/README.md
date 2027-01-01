# Knowledge base index

Everything an agent needs, in one place. `AGENTS.md` (repository root) is the mandatory entry point and wins on any difference.
The ten parts of an exportable agent and where they live in this repository:

| Part | Where |
|---|---|
| System prompt (role, identity, rules, goals) | `AGENTS.md`; pointers `CLAUDE.md`, `GEMINI.md`, `.cursor/rules/starskillforge.mdc`, `.github/copilot-instructions.md` |
| Instructions | `AGENTS.md` (mandatory workflow), `docs/checklists/pre-build.md`, `docs/checklists/pre-delivery.md` |
| Forge info | `forge-info.md` (rough capability overview; shown when the user writes the forge info command, see `AGENTS.md`) |
| Skills | `skills/` (`skills/README.md` lists them) |
| Workflows | `docs/workflows.md` |
| Knowledge base | this page: the guides below, `data/`, `templates/`, `campaigns/` |
| Decision logic | `docs/decision-logic.md` |
| Tools | `docs/tools-overview.md` (every script and every check), `DEPENDENCIES.md` |
| Memory (experience and context) | `docs/rules/` (every rule with an id; rule-to-check table `data/rules.json`), `docs/lessons.md` (working mistakes) |
| Examples (good and bad work) | `examples/good-vs-bad/`, `examples/` (structure-only build scripts) |
| Quality control | `docs/quality-system.md`, `docs/quality-bar.md`, `docs/review-prompt.md`, `tools/deliver.py` (gate), `tools/selftest.py`, `tools/selftest_examples.py` |

> **Examples are for learning, never for copying.** Never copy layout, terrain, story, names, numbers or triggers from an example.

## Guides (StarCraft II)
| File | Topic |
|---|---|
| `api.md` | High-level library API (`MapProject`, `LadderProject`) |
| `ladder-map-design.md` | Ladder and melee map design |
| `funmap-patterns.md` | Optional Arcade / custom-game design patterns per type, with sources |
| `terrain/measurements.md`, `terrain/base-layout.md` | Measured terrain and base numbers from Blizzard ladder maps |
| `format/README.md` and the other files in `format/` | What the SC2 Editor expects in a map archive (components, terrain, objects, triggers, editor invisibility) |
| [Loading screens](api.md#loading-screens-gen-loading-01) | Required loading image, title and tip for every map, including test maps (`GEN-LOADING-01` in `rules/general.md`, blocking check `loading_screen`) |
| `custom-content-notes.md` | Custom units, abilities and models: partly implemented API and checks, planned parts (editor loading unverified) |
| [`knowledge/stock-model-export.md`](knowledge/stock-model-export.md) | Exporting stock models without a game installation: CASC online storage from Blizzard's CDN, tools, steps, licence limits |
| [`knowledge/blender-workflow.md`](knowledge/blender-workflow.md) | Blender quality standard: add-ons, headless viewing, textures, cameras, measurements, comparisons, videos, import and export |
| [`knowledge/sc2-attack-sounds.md`](knowledge/sc2-attack-sounds.md) | Custom attack sounds (GEN-SOUND-01) and the stock calibration allowlist |
| [`knowledge/tech-references/`](knowledge/tech-references/README.md) | Internal tech lists per tech set (ability -> unit -> research -> building) and the custom-race/faction internal-list rule |

## Setup
| File | Topic |
|---|---|
| `install-options.md` | Installation mode (complete or specific), question list, recorded choices in `feedback/forge-install.json` |

## Process and quality
| File | Topic |
|---|---|
| `lessons.md` | Working mistakes and how to avoid them |
| `quality-bar.md`, `quality-system.md`, `review-prompt.md` | What delivery quality means, the gate, independent review |
| `provenance.md` | Provenance record |
| `decision-logic.md`, `workflows.md`, `tools-overview.md` | Decisions, step lists, every tool and check |
| `rules/` | Rule files (`general`, `missions`, `ladder-maps`, `campaign-general`, `sc2-campaign`); `data/rules.json` maps every rule to its check |
| `checklists/` | Pre-build and pre-delivery checklists |
| `feedback-loop.md`, `feedback-report.schema.json`, `fix-agent-prompt.md` | Sanitized, consent-gated error feedback loop, JSON schema, and ready-for-fix PR prompt |
