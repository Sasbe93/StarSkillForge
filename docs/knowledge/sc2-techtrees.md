# SC2 standard tech trees (WoL, HotS, LotV)

Data: `data/techtrees.json` (built by `tools/scan_techtree.py` from the local game data; do not edit by hand). Loader: `tools/lib/sc2forge/techtree.py`.
Check: `techtree_data` (TECH-DATA-01).

## Versions and stacks
| Version | Data layers | Used for |
|---|---|---|
| `wol` | Core, Liberty, LibertyMulti | Wings of Liberty multiplayer tree, `liberty` stacks |
| `hots` | + Swarm, SwarmMulti | Heart of the Swarm tree |
| `lotv` | Core, Liberty, LibertyMulti, Swarm, Void, VoidMulti, BalanceMulti (no SwarmMulti: it breaks the Carrier button and the plating upgrades) | current multiplayer, default for `TECH_STACK: multiplayer` |

Excluded although present in the data: WarHound (never shipped), MothershipCore in LotV (removed). The expected rosters in the JSON were written from knowledge (Liquipedia pages could not be fetched); they guard the scan, they are not quotations. Costs and times are current-patch values of each stack.

## Use (library)
- `needs(v, id)`, `chain(v, id)`: what a unit needs; `morphs(v, id)`, `morph_abilities(v, id)`: its morphs (ties to `MORPHS_ALLOWED` / `TechTreeAbilityAllow`, MIS-TECH-02).
- `tech_level(v, race, level, drop, add)`: deny lists for `MapProject.tech` (early: tier-1 and upgrade level 1; mid: no top tier, level 2; late/full: all).
- `available(...)`, `measure(...)`: what a player still can build; top/middle tier counts like the BW `tech_restriction` check.

## Differences between versions
See `differences` in the JSON (units, upgrades and requirement changes per version pair). Highlights: HotS adds Hellbat, Widow Mine, Swarm Host, Viper, Oracle, Tempest, Mothership Core (Mothership morphs from it); LotV adds Cyclone, Liberator, Ravager, Lurker, Adept, Disruptor, Shield Battery, removes Mothership Core and Siege tech.

## Mission design (same mechanism as the BW and WC3 forges)
Sources mirrored: BW `check_tech_restriction.py` (TECH_LEVEL line, top/middle tiers, early/mid/full rules), WC3 `tech_tiers.py` + `check_tech_progression.py` (generator deny lists, each chapter adds tech), the bw/wc3 campaign skills (tech per chapter written in the outline first).

1. **Outline first.** A campaign outline carries machine-readable lines (see `campaigns/the-long-molt/outline.md`):
   `TECH_RACE`, `TECH_VERSION` (default lotv), `TECH_CHAPTER: <n> :: <early|mid|late|full> :: +Id, +Id :: levels <1-3>` (new ids per chapter, cumulative),
   `ENEMY_TECH: <n> :: ids` (enemy unit types of the chapter) and `TECH_SAME_OK: <n> :: <reason>` for an interlude that adds nothing.
   Check `tech_progression` (MIS-TECH-05): ids exist in the tree, level and upgrade levels never fall, every chapter adds something.
2. **Brief.** `TECH_LEVEL: <level> :: <M<n> of <N> | stand-alone> :: <what the player gets and why>` (+ optional `TECH_VERSION`, `CAMPAIGN_OUTLINE`). Check `tech_level` (MIS-TECH-03):
   measured against the tree after the manifest's deny lists; NO_BASE missions are exempt; the whole tree needs `full` and a reason.
3. **Generator.** `MapProject.tech_chapter(player, outline_path, n)` denies everything outside the chapter's cumulative list (units, buildings, add-ons, upgrade levels, upgrades of
   absent units); `MapProject.tech_level(player, level, drop, add)` does the same from the tier tables. Both write the normal `TechTreeUnitAllow/UpgradeAllow` calls (MIS-TECH-01).
   Morph buttons of units the mission gives stay governed by `MORPHS_ALLOWED` (MIS-TECH-02); `techtree.morph_abilities(v, unit)` lists the candidates.
4. **Chapter fit.** `tech_chapter_fit` (MIS-TECH-04): brief chapter and level equal the outline's, nothing beyond the cumulative list, no higher upgrade level.
5. **Enemies.** `enemy_tech` (MIS-TECH-06): pre-placed enemy units belong to the enemy race and exist in the map's tech version; with an `ENEMY_TECH` line they stay inside it.
6. **Ranked maps.** `ranked_full_tech` (LAD-TECH-01): no denied tech, no start upgrade levels; ladder maps always play the full current (LotV) tree.
7. **Data.** `techtree_data` (TECH-DATA-01) keeps `data/techtrees.json` consistent. Rebuild it with `python3 tools/scan_techtree.py` after a game data update.

Questionable LotV leftovers are kept with a `note` in the JSON (`ReaperSpeed` Nitro Packs, `LiberatorMorph`): their button and requirement links are intact in the layered data, which cannot show whether a later patch pulled them from ladder play.

## Ability links (ability -> unit -> research -> building)
`techtree.ability_links(v, race)` documents every roster ability of all three races: the unit that
carries it, the research that unlocks or improves it (`None` = innate) and the building that research
sits at. It is derived data-driven from the stock ability arrays
(`tools/lib/sc2forge/data/abil_arrays.json`, generic orders dropped) plus curated passive abilities
without a button (Combat Shield, Resonating Glaives, Metabolic Boost, Dark Templar permanent cloak, ...), the Carrier's Interceptor production and the LotV multiplayer Immortal Barrier; the research building is
read from `data/techtrees.json`, never hand-written. `techtree.research_links(v, race)` is the inverse:
every research with its building, affected units and abilities, including generic weapon/armor/shield
levels. Examples (LotV): Blink -> Stalker -> BlinkTech -> TwilightCouncil;
Stimpack -> Marine -> Stimpack -> BarracksTechLab; Burrow -> Roach (and every other burrowing unit)
-> Burrow -> Lair; UpgradeToWarpGate -> WarpGate -> WarpGateResearch -> CyberneticsCore.
A research none of whose affected units is handed out is a dead button: the deny-list generators drop
it and `tech_chapter_fit` (MIS-TECH-04) fails a buyable one.

## Custom races/factions: internal list alongside every tech tree

Whenever a tech tree for a custom race or faction is requested or built —
whether it was designed by the user or by the agent — also create or update a
compact internal text/table list for it, before or alongside any chart, and
keep it updated whenever the race/faction changes. The list records, with a
tech level (early / mid / late, or the tier the design uses) on every entry:
ability -> unit -> research/upgrade -> building and the inverse (building ->
produces/researches; unit -> its abilities and upgrades), plus producer and
requirements for every building, unit and upgrade. Keep it next to the
race/faction files; chart, list and effective data must agree. Stock tech sets
in this format are in `docs/knowledge/tech-references/`.
