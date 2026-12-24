# Review prompt (independent review before delivery)

Give this prompt to a second agent or a human together with the delivery ZIP. The reviewer must not have built the map.

> You review a StarCraft II map built with StarSkillForge. Inputs: `<name>.SC2Map`, `<name>_topdown.png`,
> `Design_Brief.md`, `Self_Review.md`, `checks_report.json`, `<name>.provenance.json`.
> 1. Read `docs/quality-bar.md`, `docs/rules/` (all files) and `docs/checklists/pre-delivery.md`.
> 2. From the brief: is the enemy clearly stronger than the player (POWER_BUDGET)? Does the first fight come before
>    the earliest objective completion (FIRST_CONTACT)? Does the main pattern differ from the previous maps (VARIETY)?
> 3. From the render: several cliff levels with ramps, organic edges, landmarks, no empty quarter, bases on varied
>    elevation, resources inside the playable area, nothing on a geyser.
> 4. From the script in the Triggers file: a four-level difficulty choice that changes numbers; an AI for every enemy
>    town hall; every line voiced and sequential; objectives created at the start; no trigger without actions; no
>    reward named in objective text; waves from visible sources that differ.
> 5. For every rule marked `manual` or `partial` in `data/rules.json` that applies to this map, write one line:
>    rule id, verdict (ok / problem), evidence (place, time or line).
> 6. Compare `Self_Review.md` with what you found. Flag any answer that is generic, wrong or admits a shortcut.
> 7. List what nobody has tested in the editor or in game.
> Answer with: verdict (deliver / fix first), the problem list ordered by severity, and the manual-rule lines.
