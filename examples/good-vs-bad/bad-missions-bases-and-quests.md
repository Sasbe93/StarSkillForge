# Bad examples: bases, routes, drops, rewards, quests and proof (StarCraft II)

> **Examples are for learning, never for copying.** Do not copy layout, terrain, story, names, numbers or triggers from any case. Accidentally reusing a few general ideas is fine.

Real failure cases, written as bad pattern, why it is bad, correct pattern and the check that catches it. Own text only.

### BAD-SC2-NARROW-CENTRAL-ROUTES: Central attack routes too narrow
- **Bad pattern:** A ladder map's three central routes to the enemy were only about 6 cells wide at their narrowest.
- **Why it is bad:** They felt far too narrow. On Blizzard ladder maps the widest central route keeps at least 8, the current pool 8-14.
- **Correct pattern:** Main attack paths are as wide as on current pool maps (ladder at least 8, aim for 10-14; missions at least 14);
  only short deliberate chokes are narrow.
- **Caught by:** `central_routes`, `mission_routes`
- **Rules:** `LAD-ROUTE-01`, `MIS-ROUTE-01`

### BAD-SC2-CRAMPED-ENEMY-MAIN: Enemy base with too little build space
- **Bad pattern:** An enemy main plateau was planned small; decoration and structures left 64 free cells within 14 of the hall
  (pool mains: minimum 96, median 216).
- **Why it is bad:** The enemy cannot build and rebuild, so its AI base is weak and static.
- **Correct pattern:** Reserve a computer main plateau of ladder-main size in the layout before decorating (at least 120 free cells).
- **Caught by:** `enemy_base_space`
- **Rules:** `MIS-BASE-01`

### BAD-SC2-OVERLOADED-MEDIVAC: One dropship unloaded a whole army
- **Bad pattern:** One Medivac unloaded 12 Marines, 6 Marauders and 2 Siege Tanks; the drop helper spawned the whole cargo under one ship.
- **Why it is bad:** A Medivac holds 8 cargo slots; the drop is implausible.
- **Correct pattern:** Split the cargo over ships of real capacity; use a Hercules (30 slots) for big drops.
- **Caught by:** `drop_loads`
- **Rules:** `MIS-DROP-01`

### BAD-SC2-SILENT-UPGRADE: Units suddenly gained an upgrade
- **Bad pattern:** A side-quest reward granted Zerg armour and melee level 1 silently when the quest object was secured.
- **Why it is bad:** Units must never suddenly gain abilities or upgrades they did not have before.
- **Correct pattern:** Announce rewards beforehand and hand them over visibly; prefer units or resources.
- **Caught by:** `side_quests`
- **Rules:** `MIS-REWARD-01`

### BAD-SC2-SIDE-QUEST-PRESENTATION: Side quest poorly presented
- **Bad pattern:** The quest timer was not announced, the marker pinged before the announcing line, there was no vision on the
  target, the expiry pinged a different place, and the hold radius contained enemy base structures, so securing the target meant
  attacking the enemy main.
- **Why it is bad:** The player does not know where to go, how long it takes, or what the quest asks.
- **Correct pattern:** Announce (voiced) with the time limit, then mark the target from its own position (one consistent ping, label
  and vision), then start the countdown. The target has a ground path from the start, and no non-guard enemy structure stands in the
  hold radius.
- **Caught by:** `side_quests`
- **Rules:** `MIS-SIDE-01`

### BAD-SC2-COUNTER-OVER-OBJECTIVES: Counter panel overlapped the objectives
- **Bad pattern:** A counter panel was anchored in the top-left corner and overlapped the objectives panel.
- **Why it is bad:** Both become unreadable.
- **Correct pattern:** Counters and script panels sit at the top centre.
- **Caught by:** `counter_placement`
- **Rules:** `MIS-COUNTER-02`

### BAD-SC2-NO-AI-BASES: Enemy bases did not gather and had no AI
- **Bad pattern:** Waves were spawned by script; no AI was started, so enemy bases did not gather.
- **Why it is bad:** The enemy is static and the pressure is fake.
- **Correct pattern:** Every computer player with a town hall runs a real AI from mission start with workers that gather.
- **Caught by:** `ai_players`
- **Rules:** `MIS-AI-01`, `SC2-REAL-AI-BASES`

### BAD-SC2-RESOURCES-OUTSIDE-PLAYABLE: Minerals below the playable edge
- **Bad pattern:** Resources and an optional quest target were placed outside the playable bounds, so the quest was impossible.
- **Why it is bad:** The player cannot finish the objective.
- **Correct pattern:** Every resource, quest target and objective region lies inside the playable area with a margin.
- **Caught by:** `resources_playable`
- **Rules:** `GEN-RES-01`, `MIS-OBJ-02`

### BAD-SC2-OBJECTIVE-BEFORE-CONTACT: Main objective done before the first fight
- **Bad pattern:** The main objective was completed before the first enemy contact; there was no timing budget.
- **Why it is bad:** The mission has no tension.
- **Correct pattern:** Declare the target duration and first contact in the brief; the first contact comes before any objective can be completed.
- **Caught by:** `design_brief`
- **Rules:** `MIS-PACE-01`, `GEN-FIRST-CONTACT-BEFORE-COMPLETION`

### BAD-SC2-TEXT-ONLY-DIALOGUE: No voices
- **Bad pattern:** Dialogue was text only.
- **Why it is bad:** Campaign missions need real voice lines.
- **Correct pattern:** Every subtitle line has a voice file, a portrait and a delivery note; lines never overlap.
- **Caught by:** `voice`, `voice_delivery`
- **Rules:** `MIS-VOICE-01`, `MIS-VOICE-02`, `MIS-VOICE-03`, `SC2-REAL-VOICE`

### BAD-SC2-STATIC-IS-PROOF: Calling a static pass a proof
- **Bad pattern:** A fix was reported as done because the static checks passed, and the user still saw the bug.
- **Why it is bad:** Static and structural checks are predictions; only the editor and the game show the result.
- **Correct pattern:** Say which proof level was reached and what the user must test; list known blind spots.
- **Caught by:** no check - reporting rule, reviewed by hand
- **Rules:** `GEN-DEL-05`, `GEN-HONEST-PROOF-LEVEL`

### BAD-SC2-HOLLIN-REACH-V1-OPEN-PLATEAU: A "cave" infiltration that was an open plateau
- **Bad pattern:** Hollin Reach v1 called itself caverns but was a wide open station plateau (corridor share 0.20) with two routes right at the start, a pointless mineral line and gas, a player Overseer and enemy Ravens flying over every wall, and only 19 vs about 150 supply.
- **Why it is bad:** Air reaches every spot of a cave map, a second start route is a choice without meaning, and resources nobody can use read as a leftover; with a ratio under 9 the squad simply fights its way through.
- **Correct pattern:** Carve chambers and tunnels out of solid mass, narrow cave ramps, one route at the start with branches later, no resources and no air in a cave, enemy supply at least 9 times the start (v2: 14 vs 200).
- **Caught by:** `hero_corridors`, `hero_cave_share`, `hero_start_routes`, `hero_cave_air`, `hero_forces`, `base_layout`
- **Rules:** `MIS-HERO-03`, `MIS-HERO-04`, `MIS-HERO-08`, `MIS-HERO-11`, `MIS-HERO-12`, `MIS-NOBASE-01`

### BAD-SC2-HOLLIN-REACH-V1-GIMMICK-HERO: A hero with changed stats and a scripted lure ability
- **Bad pattern:** Venn (a Queen) got Speed 2.95 (about 7.9 on creep), lost her Burrow to a story excuse and got "False Echo", a mission-only lure that blinded sensors and pulled guards.
- **Why it is bad:** The player did not understand the ability and the hero no longer played like the unit she is; the owner calls such mission-only abilities junk.
- **Correct pattern:** The stock unit with a name, a look and the Heroic flag; every stock ability including Burrow (own burrow pair); new abilities only with a stock model, an obvious purpose and a reason line.
- **Caught by:** `hero_stock_kit`
- **Rules:** `MIS-HERO-10`

### BAD-SC2-HOLLIN-REACH-V1-BLIND-ALARMS: Alarms that saw through walls and through disguises
- **Bad pattern:** Watchlights raised the alarm on plain range through cave walls (owner vision of the spot was enough) and on transformed Changelings; a reactive line played twice in a row; a giant ice formation could be walked into.
- **Why it is bad:** Stealth only works when the player can read what a sensor sees; every unit and ability must be thought through before the feature is built.
- **Correct pattern:** Line of sight over terrain and pathing, searchlight cones, disguised Changelings ignored, a cooldown for reactive lines; no-pathing under the whole visual disc of every solid doodad.
- **Caught by:** `stealth_rules`, `voice`, `walkthrough_rocks`
- **Rules:** `MIS-ALARM-04`, `GEN-DOOD-03`

### BAD-SC2-HOLLIN-REACH-V2-UNPLAYABLE: A delivered mission with five claimed fixes that were not fixed
- **Bad pattern:** Hollin Reach v2 shipped after static passes. In play it was "unplayable": the actor events re-pointed deep
  slots by index (in-game "event without a triggering message / invalid Send" errors on Watchlight, Tracer, Venn), the tunnels
  were 4-6 cells wide for up to 42 cells at a stretch with no chambers, the hero was a plain 175-life Queen with Creep Tumor and
  Burrow on column 3, Zerglings and Hydralisks showed Baneling/Lurker morphs with no nest, Easy played like Normal because the
  70 % scale touched only waves (the pre-placed guards were identical), 14 units and 16 patrol/spawn points stood on unwalkable
  cells (units popped across cliffs), and tall doodads hid the Nydus Worm and the pack.
- **Why it is bad:** Each item had been reported as fixed from a static check that did not measure the real thing (cell-level
  walk compared with block-level Blizzard limits, a ratio instead of encounters, actor events judged by their text, not by the
  merged array the engine builds).
- **Correct pattern:** Measure like with like (same block method on both sides), simulate the engine's merge, state limits in
  both directions, count hero strength, and never call something fixed without engine-level evidence.
- **Caught by:** `unit_actor_wiring`, `hero_corridor_widths`, `hero_stock_kit`, `hero_card_positions`, `player_morphs`, `difficulty_easy`, `hero_encounters`, `placement_walkable`, `doodad_occlusion`
- **Rules:** `GEN-CUSTOM-02`, `MIS-HERO-13`, `MIS-HERO-10`, `MIS-HERO-14`, `MIS-TECH-02`, `MIS-DIFF-03`, `MIS-DIFF-04`, `MIS-PLACE-03`, `MIS-VIEW-01`

