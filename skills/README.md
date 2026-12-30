# Skills

Self-contained skill files (`SKILL.md` with YAML frontmatter: `name` and a `description` that says when to use it) for
agents that load skills. Each skill is short and points to the guides, rules, tools and checks of this repository.
`AGENTS.md` stays the single mandatory entry point; the skills split its content by task.

| Skill | Use it when |
|---|---|
| [`sc2-campaign-maps`](sc2-campaign-maps/SKILL.md) | planning, building, fixing or delivering a StarCraft II campaign mission or campaign (`.SC2Map`) |
| [`sc2-editor`](sc2-editor/SKILL.md) | technical map file work: components, terrain files, triggers, editor visibility |
| [`sc2-ladder-maps`](sc2-ladder-maps/SKILL.md) | designing or building ladder/melee maps |
| [`sc2-new-content`](sc2-new-content/SKILL.md) | designing or building new units, buildings, heroes, abilities, upgrades |
| [`sc2-custom-models`](sc2-custom-models/SKILL.md) | giving a unit, building or doodad a custom look (composed or imported model) |
| [`sc2-model-building`](sc2-model-building/SKILL.md) | building or animating a new `.m3` model (image to 3D, Blender, m3studio export, bounds, checks, preview video) |
| [`sc2-quality-gate`](sc2-quality-gate/SKILL.md) | self-review, the delivery gate, provenance and honest reporting |
| [`sc2-tech-tree-layout`](sc2-tech-tree-layout/SKILL.md) | drawing, laying out, reviewing or fixing a StarCraft II tech tree chart (tiers, placement, researches, badges, requirement edges, self-review checklist) |
| [`sc2-feedback-and-learning`](sc2-feedback-and-learning/SKILL.md) | handling playtest feedback, learning mode, keeping examples current |
| [`skillforge-updates`](skillforge-updates/SKILL.md) | changing, fixing or reviewing the rules, checks, tools or docs of this repository (mandatory before any such change) |

**Rule for every skill: examples are for learning, never for copying.** Do not copy layout, terrain, story, names,
numbers or triggers from any example mission, design brief or good/bad case. Take only the principle. Accidentally
reusing a few general ideas is fine. See `examples/good-vs-bad/README.md`.

Custom units, abilities and models are partly implemented in the library (`sc2forge.custom`, check `custom_content`);
the current state, the parts still planned and the open points are in `docs/custom-content-notes.md` (editor loading unverified). The decision rules behind the skills are in `docs/decision-logic.md`, the
step lists in `docs/workflows.md`.

**Idea feasibility briefing (every skill):** when the user proposes an idea or approach, first tell them what the game and its editor can and cannot do for it (hard limits, what works, partial options with trade-offs, realistic alternatives) and let them choose before building (`GEN-FEASIBILITY-01`, `docs/rules/general.md`).

**Research before building an unfamiliar aspect (every skill):** before working in an area not done before, research how it is done correctly (stock files and data, editor and format docs, community references), design an own comparison against the reference, and record the findings as rules and checks before or while building (`GEN-RESEARCH-01`, `docs/rules/general.md`).
