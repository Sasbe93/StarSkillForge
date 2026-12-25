---
name: sc2-tech-tree-layout
description: Use when drawing, laying out, reviewing or fixing a StarCraft II tech tree chart (stock or custom race, campaign tech overview) - tier structure, node placement, researches and upgrades, badges and add-ons, requirement edges, bundling, and the self-review checklist.
---

> **Examples are for learning, never for copying.** Do not copy layout, terrain, story, names, numbers or triggers from any example mission, note or case (good or bad). Take only the principle. Accidentally reusing a few general ideas is fine.

# StarCraft II: tech tree layout and QA (StarSkillForge)

Layout and content rules for tech tree charts, plus a self-review checklist. Game data for auditing requirements: `data/techtrees.json` (stock trees per version WoL, HotS, LotV; see `docs/knowledge/sc2-techtrees.md`).
The optional companion app Tech-Tree-Maker (installed only if chosen at setup, see `docs/install-options.md`) draws such charts and runs layout checks; this repository itself has no tech-tree layout validator.

> Automated and static checks catch structural problems only. They are **not** a substitute for a visual review: inspect every new or changed tree at full size and in close-ups around dense hubs, group frames and tier transitions.

## 1. Tiers
- **Tiers follow real requirement depth**, top to bottom. Normally three tiers; add tiers only when real requirements justify them. The main unlocking building of a tier (e.g. Hatchery, Lair, Hive; Command Center; Nexus) sits at the far left of that tier's first row.
- **Buildings with the same requirement set sit in the same tier** (e.g. Terran Armory and Starport both need the Factory, so both sit in Tier 2).
- **Half tiers** are used where the game has intermediate requirement depth, labelled with a decimal point: `Tier 1`, `Tier 1.5`, `Tier 2`, `Tier 2.5`, `Tier 3`. StarCraft II has half tiers, e.g. Terran Fusion Core at Tier 2.5; Protoss also has intermediate requirement depth.
- **Tier labels on the left show only the tier** (e.g. `Tier 2`), never unlocking building names and never extra lines.
- **The first row of each tier holds only buildings.** Units come in a second row below their producing building.
- A unit that is **unlocked later but produced by an earlier building** sits in the later tier, under its producer (aligned with the producer's column), not in the producer's own tier.
- Keep the layout compact: no dead gaps, no empty columns or rows between connected items.

## 2. Node placement
- **A building's units sit side by side in one row** below that building. Vertically stacked units are acceptable where space is tight; for Zerg, avoid tall stacks of larva units (see section 6).
- **Morph units sit directly next to their source units** (e.g. Archon next to the High Templar and Dark Templar, Lurker next to Hydralisk, Baneling next to Zergling).
- **Building-wide / general researches sit directly under their building**, never off to the right in the building row and never under an unrelated unit. If more space is needed, they may move one row further down, but must stay under their building.
- **A research or upgrade that benefits a specific unit sits directly under that unit**, close to both the unit and its research building.
- **An upgrade benefiting 2-3 units** sits directly under one of them and shows the other beneficiaries unambiguously (badge or a single group-frame link).
- **Prerequisite buildings sit close to what they unlock.** Order columns so requirement edges are short and long cross-tree edges are avoided.

## 3. Requirements and content
- **Show only real requirements.** Do not invent prerequisite edges; place a unit near what it really needs.
- **Every node's build requirement must be clearly visible**, by an edge, by placement directly under or beside its parent, by a group frame, or by a compact requirement chip. **Flag any node without a visible requirement.**
- The leftmost building of a tier row can imply the tier requirement for the buildings on that row, if the legend says so. Extra or cross-tier prerequisites and upgrade level gates use compact chips or card notes (e.g. `L2: Hive`) instead of long lines.
- **No real upgrade may be missing.** Check every unit, building, research and upgrade against the **current game data** (patch/version noted on the tree), including upgrades added, moved or removed in later patches. Report ambiguous sources honestly.
- **Alternative requirements (A OR B) are visibly distinct from AND requirements** (e.g. a shared OR marker or style) and have a legend entry.
- **Count or alternative annotations use at most two words** (e.g. `2× any`, `Lv 2–3`), never explanatory sentences.
- All text in the tree, legend and notes is English. Do not repeat level counts that the card already shows.

## 4. Badges, add-ons and frames
- **General weapon/armour upgrades** appear as badges **on the upgrade node itself**, with small matching badges on the units that benefit. **Never add a separate row of badge nodes** at the bottom that repeats the upgrades.
- **Terran add-ons** (Tech Lab, Reactor) shown as badges must still appear **once as their own building node**, set apart from the other buildings (e.g. in a small "Add-ons" frame) in the tier where they become available, with no connection lines (the badges carry the link).
- **Every badge type used has a clearly readable legend entry** (icon swatch plus short meaning).
- **Group frames** enclose sibling nodes that share one requirement, so a single line goes to the frame instead of many parallel lines. Check that no unrelated node falls inside a frame.
- Too many lines make a tree unreadable: **omit edges that placement already implies** (tier row, under building, beside unit), and use group frames and icon badges wherever they fit. Never leave a loose node: a node that is not directly adjacent to its parent needs a visible incoming edge, frame line or chip.

## 5. Edges
- **Bundle edges from the same origin with the same relation type** into one shared orthogonal trunk that branches off only near the targets (T/bus junctions with small junction dots). Never draw parallel overlapping lines or crossing tangles. Edges from different origins never share a lane.
- Lines run through gutters, never behind or under nodes; nodes never overlap; arrowheads are clear.
- **Every line must be traceable from source to target.** Trace each major hub by eye on the exported image.
- Replace long cross-tree edges with adjacent placement, tier-row implication, a group frame or a requirement chip.

## 6. Larva-style production
- Zerg units come from **Larva** at the Hatchery, Lair or Hive. Give the producing building its own **"Larva Production" ability box** instead of a Larva unit node with edges to every unit.
- Place each larva-produced unit under the building that unlocks it (e.g. Hydralisk under the Hydralisk Den), and use **group frames or badges** (e.g. a small larva badge) instead of stacking many units or drawing a line to each.
- Check Zerg requirements and upgrades against current data, e.g. the Ultralisk Cavern needs the Hive, and Ultralisk upgrades include both Chitinous Plating and Anabolic Synthesis.

## 7. Tools and automatic checks
- Stock tree data: `data/techtrees.json` (`tools/scan_techtree.py` builds it from local game data); `tools/selftest_tech.py` tests the tech checks of maps, not chart layout.
- If Tech-Tree-Maker is installed, run its schema validation, rule checks and layout checks on the chart, and still do the visual review.

## 8. Self-review checklist (QA)
Answer every line in writing before delivery, and say which points were checked only visually.
1. Tiers run top-down by real requirement depth; same-requirement buildings share a tier; half tiers labelled `Tier N.5` only where the game has them.
2. Tier labels show only the tier.
3. First row of every tier: buildings only; units in a row below their producer; later-unlocked units sit in the later tier under their producer.
4. Morph units next to their source units; units of one building side by side.
5. Building-wide researches under their building (at most one extra row down); unit-specific researches directly under their unit.
6. Every node has a visible requirement; nodes without one are flagged and fixed. Only real requirements are drawn.
7. No real unit, building or upgrade missing versus current game data; version noted.
8. OR alternatives distinct from AND, with legend entry; annotations at most two words.
9. General weapon/armour upgrades: badge on the upgrade node, small badges on units, no repeated badge row.
10. Add-on/badge buildings appear once as their own node, set apart; every badge type has a legend entry.
11. Prerequisites close to what they unlock; no long cross-tree edges; edges bundled into shared trunks; no overlaps, tangles or lines under nodes; every line traceable.
12. Implied edges omitted, group frames and badges used, no loose nodes.
13. Larva-style production shown as described in section 6.
14. Compact layout, fitting title icon, English text.
15. Visual review of the full export and close-ups done; if automatic checks were run, their result is reported as structural only.
