# Internal StarCraft tech references (agent lookup)

Purpose: know quickly which ability belongs to which unit, which research unlocks
it, and at which building that research sits — for every StarCraft II tech set,
so mission tech locks never offer dead buttons and variants are not mixed silently.

| File | Contents | Source |
|---|---|---|
| `melee-wol.md` | WoL melee: roster, ability->unit->research->building, research->units | generated from repo data |
| `melee-hots.md` | HotS melee, same format | generated from repo data |
| `melee-lotv.md` | LotV melee (current), same format | generated from repo data |
| `coop-commanders.md` | All 18 co-op commanders: hero/top bar, core units, signature buildings/research, prestiges | curated summary, verify IDs in co-op data |
| `campaign-variants.md` | WoL armory/research/mercenaries, HotS strains/mutations/Kerrigan, LotV War Council/Spear of Adun, Nova loadouts | curated summary, verify IDs in campaign data |

Regenerate melee files after a game-data update (`tools/scan_techtree.py`, then
re-derive from `techtree.ability_links` / `techtree.research_links`).
Curated files carry no copied game text; names/relationships only.

## Custom races/factions: internal list alongside every tech tree

Whenever a tech tree for a custom race or faction is requested or built —
whether it was designed by the user or by the agent — also create or update a
compact internal text/table list for it, before or alongside any chart, and
keep it updated whenever the race/faction changes. The list records, with a
tech level (early / mid / late, or the tier the design uses) on every entry:

- ability -> unit -> research/upgrade -> building, and the inverse
  (building -> produces/researches; unit -> its abilities and upgrades);
- producer and requirements for every building, unit and upgrade.

Keep the list next to the race/faction files (for example
`races/<name>/tech_reference_<name>.md`, or beside the map project that defines
the race). It is the working reference the chart and the map data are checked
against; chart, list and effective data must agree.
