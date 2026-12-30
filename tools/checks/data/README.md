# Derived stock data tables

These tables hold derived facts (ids, positions, links) from the StarCraft II GameData. No Blizzard file is copied.

## Stock layers

Generate stock tables from the clean extracts under `ref/sdt`:

- multiplayer: `sdt/mods/` core, liberty, libertymulti, swarm, swarmmulti, void, voidmulti, and `balancemulti` on top
- Liberty campaign: `sdt/mods/` core, liberty, and `sdt/campaigns/liberty.sc2campaign`

Do not use `ref/gd_extra`. Its mod copies differ from the clean extracts, and its `voidmulti.sc2mod` `UnitData.xml`
(about 176 KB, against about 93 KB in `sdt/mods/voidmulti.sc2mod`) contains units and command-card entries that no clean
layer has. For example, it adds the passive buttons `EvolveChitinousPlating` and `EvolveAnabolicSynthesis2` in row 1 of
the Ultralisk card and `ResearchHighCapacityBarrels` and `ResearchSmartServos` to the Hellbat (`HellionTank`) card, and it
appends the burrow buttons of other Zerg units to many Zerg cards. A table built from `gd_extra` therefore reports stock
buttons and positions that the multiplayer game does not have.

## stock_command_cards.json.gz and stock_unit_info.json.gz

Rebuilt with `python3 tools/scan_command_cards.py [/path/to/sc2/ref]` from the clean layers above.

Command-card merge used for the stock table:

- An indexed `CardLayouts` or `LayoutButtons` edits that card or slot; `removed="1"` clears it.
- An unindexed `LayoutButtons` appends a button, unless the card already holds a button with the same `Face`, `Type`,
  `AbilCmd` and `Behavior`. Later stock layers repeat additions of earlier layers, sometimes with a new position or
  requirement (for example the Factory Thor and Hellbat buttons, or the Adept Resonating Glaives passive), so the later
  entry replaces the earlier button in its slot.
- After each layer, an earlier slot that holds the same button at the same position as a later slot is dropped. A later
  layer can write a button into a new index while the same button stays in the slot where it was appended earlier
  (Oracle `OracleWeaponOn`, Raven `Detector`).

Map and mod data is still merged with `merge_cards`, which keeps plain append semantics, so a map that appends a button
twice is still reported.

Verified clean multiplayer cards (buttons as Face, type, row, column):

- Roach: RapidRegeneration passive at row 2 column 1; BurrowDown row 2 column 4; Ravager row 2 column 0.
- Ultralisk: Frenzied passive at row 2 column 0; BurrowDown row 2 column 4.
- Adept: AdeptPiercingUpgrade (Resonating Glaives) passive at row 2 column 1; AdeptPhaseShift row 2 column 0.
- Hellbat (HellionTank): MorphToHellion row 2 column 0; no passive button.
- Zealot: Charge (active command) row 2 column 0.
- Baneling: Explode (active command) row 2 column 0; no passive button.

`tools/selftest_stock_cards.py` asserts these cards, the absence of the `gd_extra` entries, the absence of repeated
buttons and the merge semantics.

## Other tables

`stock_morph_unlocks.json.gz` and `stock_ability_requirements.json.gz` are generated from the clean `sdt` layers.
`stock_missiles.json.gz`, `stock_morph_actors.json.gz` and the actor tables in `tools/lib/sc2forge/data/` are still
generated through `scan_unit_actors.layers`, which reads `ref/gd_extra`; they hold actor events and projectile links,
not command cards.

stock_unit_assets.json.gz (tools/scan_unit_assets.py) and stock_unit_traits.json.gz (tools/scan_unit_traits.py) are also generated from the clean sdt layers above.
Pass the reference folder to these scanners as the first argument, or set SC2_REF; the same applies to tools/scan_unit_actors.py.
