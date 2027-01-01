# StarCraft II: mission and map rules

Rules learned from the owner's play-tests and reviews of earlier maps. Follow them unless the design note names an exception with a reason.

Each rule has a stable ID, the rule, **why** it exists (the concrete failure in an earlier map that caused it), how to
**verify** it, and its **enforcement**: `automated` (a check fails the map), `partial` (a check covers part, the rest is
your judgement) or `manual` (no tool can judge it; answer it in the design note and self-review). The rule-to-check
table is `data/rules.json`; the `rules_traceability` check (`python3 tools/checks/check_repo_clean.py`) keeps both in sync.

### SC2-OPENS-IN-EDITOR: The map opens fully in the SC2 Editor

- **Rule:** Every map opens in the StarCraft II Editor with all units, doodads, regions and triggers visible and editable, not only in game. Write every file a real map has (including the version files only the editor reads), no leftovers from a template header, and no objects owned by undefined players.
- **Why:** A generated mission ran in game but the editor showed no units or doodads; its whole logic lived only in MapScript.galaxy with empty Triggers and would be lost on save.
- **Verify:** Structural comparison with real ladder maps; the owner opens the map in the editor.
- **Enforcement:** partial - checks: `editor_structure`, `template_leftovers`, `galaxy_script`

### SC2-LOGIC-IN-TRIGGERS: Mission logic survives an editor save

- **Rule:** Mission logic lives in the trigger data the editor regenerates the script from, not only in a hand-written MapScript.galaxy that the editor overwrites.
- **Why:** A mission's logic would have vanished the first time the owner saved it.
- **Verify:** Manual until an SC2 check exists.
- **Enforcement:** automated - checks: `triggers_persist`

### SC2-FOUR-DIFFICULTIES: Four difficulties: Easy, Normal, Hard, Brutal

- **Rule:** Every mission supports Easy, Normal, Hard and Brutal, and a stand-alone map can reach all four (it must not silently fall back to Normal when no campaign setting exists).
- **Why:** Hard and Brutal were unreachable when the map was played on its own.
- **Verify:** Manual until an SC2 check exists.
- **Enforcement:** automated - checks: `difficulty`

### SC2-REAL-VOICE: Dialogue is voiced

- **Rule:** Missions need real voice lines, not text only.
- **Why:** A mission delivered every line as text.
- **Verify:** Manual.
- **Enforcement:** automated - checks: `voice`

### SC2-REAL-AI-BASES: Enemy bases run a real AI and mine

- **Rule:** Scripted attacks are acceptable, but computer opponents that control their bases sensibly (mine, build, rebuild) are better; enemy bases have economy and real expansions.
- **Why:** Generic enemy bases never mined and never acted; waves were only spawned by script.
- **Verify:** Manual.
- **Enforcement:** partial - checks: `ai_players`

### SC2-REAL-CLIFF-LEVELS: Terrain uses real cliff levels and ramps

- **Rule:** Use several cliff levels with real ramps, learned from Blizzard campaign maps and ladder maps (whose layout resembles Brood War maps). Pathing-blocker ridges are not cliffs. Map edges are designed.
- **Why:** One flat level with rock pathing-blocker ridges looked awful.
- **Verify:** Manual until an SC2 terrain check exists.
- **Enforcement:** partial - checks: `terrain_quality`

### SC2-PLAYABLE-AREA-CONTENT: Everything the player needs is inside the playable area

- **Rule:** Resources, objectives and quest targets lie inside the playable bounds and are reachable.
- **Why:** Mineral fields lay outside the playable area at the bottom edge, so a side quest could not be finished.
- **Verify:** Manual.
- **Enforcement:** automated - checks: `resources_playable`

### SC2-GEYSERS-BUILDABLE: Geysers are free of doodads and blockers

- **Rule:** Every geyser has clear footprint ground so a refinery can be built; no doodad or pathing blocker under or around it.
- **Why:** The natural expansion's geyser sat on a doodad and could not take a refinery.
- **Verify:** Manual.
- **Enforcement:** automated - checks: `geyser_clearance`

## Carried over from BroodSkillForge (Brood War missions), adapted to StarCraft II

Source: BroodSkillForge `docs/rules/bw-missions.md` (34 Brood War rules). The 58 game-independent `GEN-*` rules of
BroodSkillForge `docs/rules/general.md` were already imported into `docs/rules/campaign-general.md`. Each rule below
keeps its Brood War origin in brackets; where a StarCraft II rule already says the same, the existing rule is named.

### SC2-FROM-BW-LEGAL-PLACEMENT: Buildings, resources and units stand on legal ground
- **Rule:** Buildings of every player stand only on buildable ground and never overlap doodads, buildings, resources or units. Minerals and geysers sit on buildable ground, never on unwalkable low ground or a doodad. Units stand on reachable ground; no stuck units on cliffs. [BW-LEGAL-PLACEMENT]
- **Enforcement:** manual - no placement-overlap check for buildings and doodads yet; the design note lists each base and the preview is looked at. Related checks: `base_spots_clear`, `geyser_clearance`, `objects_in_playable`.

### SC2-FROM-BW-WORKERS-AT-THE-HALL: Start workers stand at the town hall or already mine
- **Rule:** At mission start workers stand next to the town hall or already mine between it and the minerals; workers of pre-placed computer bases gather from the first seconds. [BW-WORKERS-AT-THE-HALL]
- **Enforcement:** manual - worker positions relative to hall and minerals are not measured yet; reviewed in the preview.

### SC2-FROM-BW-MINERAL-LINES: Mineral lines are Blizzard arcs with mixed field types
- **Rule:** Mineral lines are staggered arcs like Blizzard maps, never straight flush rows; mix mineral field types; computer bases get normal resource amounts. [BW-ENEMY-RESOURCES-AND-MINERAL-LINES]
- **Enforcement:** partial - `base_layout` checks mineral count and hall-to-mineral and hall-to-geyser distances (GEN-RES-03); the arc shape and type mix are reviewed by eye.

### SC2-FROM-BW-ENEMIES-STRONGER: Enemies start clearly stronger and spread out
- **Rule:** Enemies start with clearly more buildings and units than the player in every mission; later missions spread enemy forces across several bases, outposts and expansions. Routes into enemy mineral lines are protected by terrain or static defence. [BW-ENEMIES-OUTNUMBER-THE-PLAYER]
- **Enforcement:** manual - enemy-to-player strength comparison is not automated; the brief POWER_BUDGET lists both forces.

### SC2-FROM-BW-SAME-FACTION-ENEMIES: Several enemy players of one faction are normal
- **Rule:** Not every mission needs several enemy races; two or more computer players of the same faction are common. Enemy factions fighting each other is rare and needs a story reason. [BW-SAME-FACTION-ENEMIES-OFTEN]
- **Enforcement:** manual - campaign-level design judgement.

### SC2-FROM-BW-DETECTION-AGAINST-CLOAK: Enemies detect when the player can cloak
- **Rule:** If the player has cloaked or burrowed units, enemies have mobile detectors and static detectors in their bases, unless missing detection is deliberate mission design. [BW-DETECTION-AGAINST-CLOAK]
- **Enforcement:** manual - needs knowledge of the player's roster and stealth; answered in the design note.

### SC2-FROM-BW-NO-WORKER-RAIDS: Enemy workers stay home
- **Rule:** Attack-wave triggers never pick up workers; computer scouting with workers is limited. [BW-NO-WORKER-RAIDS]
- **Enforcement:** manual - `vsf_Wave` creates new units of the given type, but units picked from placed groups by mission code are not analysed; script review.

### SC2-FROM-BW-WAVES-REACH-THE-BASE: Attack waves attack into the base
- **Rule:** Waves target a point inside the player base and are re-ordered periodically until they die; they never idle in front of the base. Five or more waves need at least three compositions and visible escalation. [BW-WAVES-REACH-THE-BASE]
- **Enforcement:** partial - the library helper `vsf_Wave(player, unitType, count, from, target)` re-issues an attack order to the target every 15 s; `wave_padding` checks for copied waves (MIS-WAVE-01). The target point and escalation are reviewed in the script.

### SC2-FROM-BW-TECH-BY-MISSION: Tech follows campaign tiers
- **Rule:** Each mission unlocks a fitting tech tier with matching upgrades. Units that need research are only available with that research. Weapon and armour upgrades of a race go to the same maximum level; an upgrade is only researchable if the player can field units that benefit. [BW-TECH-BY-MISSION]
- **Enforcement:** manual - no tech or upgrade restriction check in the forge yet; the design note lists the tech.

### SC2-FROM-BW-BRIEFING-OBJECTIVES: Objectives are shown at briefing start; short objective lines
- **Rule:** Objectives are shown at the start of the briefing. Gaps between speakers are about 0.5-1 s. Terminology is StarCraft, never Warcraft. Main objectives are short; optional objectives are introduced during the mission; progress counts use a live counter, not rewritten objectives. [BW-BRIEFING-STANDARD, BW-OBJECTIVES-BOX-FITS]
- **Enforcement:** partial - `briefing` checks that the main objective is created at mission start (MIS-BRIEF-01), `voice` checks the line order (MIS-VOICE-02); length, terminology and live counters are reviewed by hand.

### SC2-FROM-BW-DIALOGUE-LOUD: Voice lines are louder than unit sounds; pause for important dialogue
- **Rule:** Dialogue never overlaps, plays louder than unit sounds, and the game pauses during important dialogue where fitting and resumes after the audio. [BW-DIALOGUE-SEQUENTIAL-AND-LOUD]
- **Enforcement:** manual - order is checked (`voice`); volume and pausing depend on the playback settings and need an in-game test.

### SC2-FROM-BW-SPEAKER-FITS: The portrait unit fits the speaker
- **Rule:** Each named character speaks through a unit type whose portrait and voice fit the character (no worker portrait for an officer, no male unit for a woman, no Terran pilot portrait for a Zerg broodmother). [BW-SPEAKER-UNIT-FITS] See MIS-VOICE-06 for the speaker registry, portrait race/faction and introduction beats.
- **Enforcement:** partial - `speaker_registry` checks the brief SPEAKERS registry against the build script's `speaker()`/`say()` declarations, the portrait race/faction and the introduction beat (MIS-VOICE-06), `speaker_gender` the gender fit (MIS-VOICE-04); whether the portrait also fits the character's rank and personality is reviewed by hand.

### SC2-FROM-BW-CAMERA-SHOWS-THE-EVENT: Camera moves show what they point at
- **Rule:** Reveal vision at a camera target before any pause or dialogue starts; ping the minimap; never move into black unexplored area; remove temporary reveals afterwards. [BW-CAMERA-SHOWS-THE-EVENT]
- **Enforcement:** manual - cinematic scripts are reviewed by hand; in-game test.

### SC2-FROM-BW-HAZARDS-VISIBLE: Hazards are visible and hit everyone
- **Rule:** Hazards are shown with a visible effect where they hit. Natural hazards hit every faction in the zone unless the story says otherwise. [BW-HAZARDS-SHOWN-WITH-DEATH-EFFECTS]
- **Enforcement:** manual - the Brood War trick (kill an effect-only unit for its death animation) is replaced by StarCraft II actors or effects; hazard scripts are reviewed by hand.

### SC2-FROM-BW-RESCUE-PLAUSIBLE: Rescue scenes are plausible and rescues trigger
- **Rule:** Rescuable units never stand peacefully next to hostile units in range; survivors are entrenched or hidden. [BW-RESCUE-PLAUSIBLE]
- **Enforcement:** manual - rescue layouts are reviewed in the preview and the script.

### SC2-FROM-BW-HERO-COLOURS: Important heroes are recognisable
- **Rule:** Commanders, generals and antagonists get a distinct colour or player slot; player heroes that must survive have matching defeat triggers. [BW-HERO-COLOURS-AND-SLOTS]
- **Enforcement:** manual - StarCraft II player colours are set per player; review the roster.

### SC2-FROM-BW-ALLIES-SHARE-VISION: Allies share vision both ways
- **Rule:** Every player allied with a human shares vision both ways. [BW-ALLIES-SHARE-VISION]
- **Enforcement:** manual - alliance settings are not read yet.

### SC2-FROM-BW-NO-HARD-SEAMS: No rectangular texture patches or hard seams
- **Rule:** Textures blend with soft transitions; cliffs blend into the terrain; no black patches. [BW-NO-HARD-TILE-SEAMS]
- **Enforcement:** partial - `cliff_vertex_rule` catches the inverted cliff shapes that render as black stepped holes (GEN-TER-06), `cliff_cell_shapes` the black squares beside ramps (GEN-TER-10), `terrain_tables` the texture weight sums (GEN-TER-07); texture seams are reviewed in the preview.

### SC2-FROM-BW-ORGANIC-TERRAIN: Campaign terrain is organic and asymmetric
- **Rule:** Campaign maps use irregular, winding, asymmetric cliffs, plateaus with enough ramps (often with enemies on top) and natural edges; no square multiplayer-style blocks. [BW-ORGANIC-CAMPAIGN-TERRAIN]
- **Enforcement:** partial - `terrain_quality` measures levels, ramps and edges (GEN-TER-01..04); the organic look is judged in the preview.

### SC2-FROM-BW-EXPANSIONS-VARY: Expansions vary; no free melee natural by default
- **Rule:** Do not default to a same-looking, easily reachable natural next to the main; expansions vary in placement and are contested or guarded, free only sometimes. [BW-EXPANSIONS-VARY]
- **Enforcement:** manual - layout judgement in the design note BASES.

### SC2-FROM-BW-ROTATE-TILESETS-AND-RACES: Rotate tilesets and player races
- **Rule:** Rotate tilesets across campaigns and missions; for test missions draw race and tileset at random and build the story around them. [BW-ROTATE-TILESETS-AND-RACES]
- **Enforcement:** manual - campaign planning.

### SC2-FROM-BW-BUNKERS-MANNED: Bunkers are manned
- **Rule:** Pre-placed bunkers are occupied. [BW-BUNKERS-MANNED]
- **Enforcement:** manual - loaded units are not read from the Objects component yet.

### SC2-FROM-BW-BASE-LOSS-DEFEAT: Base missions can be lost
- **Rule:** A base mission has a defeat when the base (its town halls) is lost. [BW-BASE-LOSS-DEFEAT]
- **Enforcement:** manual - defeat triggers are reviewed in the script; self-review question 7.

### SC2-FROM-BW-MORPHING-TARGETS: Destroy targets count every morph stage
- **Rule:** A kill condition on a building that can morph (Hatchery, Lair, Hive; Command Center, Orbital Command, Planetary Fortress) counts every morph stage. [BW-MORPHING-TARGETS]
- **Enforcement:** manual - script review of the count conditions.

### SC2-FROM-BW-TAKEOVER-BASES: Handed-over bases have resources
- **Rule:** A base handed to the player has minerals within reach, or a stated reason. [BW-TAKEOVER-BASES-HAVE-RESOURCES]
- **Enforcement:** manual - reviewed in the preview and design note.

### Carried over already, or already covered by a StarCraft II rule
| Brood War rule | Covered by |
|---|---|
| 58 game-independent `GEN-*` rules (general.md) | `docs/rules/campaign-general.md`, same IDs (imported earlier) |
| BW-START-RESOURCES-SET | MIS-START-02 (`start_resources`) |
| BW-COMPUTER-AI-RUNS | MIS-AI-01, SC2-REAL-AI-BASES (`ai_players`) |
| BW-VISIBLE-WAVE-SOURCES | MIS-WAVE-01 (`wave_padding`) |
| BW-DIALOGUE-SEQUENTIAL-AND-LOUD (order part) | MIS-VOICE-02, GEN-DIALOGUE-TIMING (`voice`) |
| BW-PLAYER-SLOTS-VALID | EDITOR-03 (`editor_structure`) |

### Skipped (specific to the Brood War engine or its editors)
| Brood War rule | Reason |
|---|---|
| BW-STANDARD-MAP-SIZES | Brood War tile sizes and the 4048-byte UNIS section; StarCraft II sizes are covered by LAD-SIZE-01 for ladder maps |
| BW-OPENS-IN-SCMDRAFT | ScmDraft 2 is a Brood War editor; the StarCraft II equivalent is SC2-OPENS-IN-EDITOR |
| BW-REAL-UNIT-IDS | Brood War unit ID table; StarCraft II unit and doodad ids are checked against Blizzard ActorData during builds (no separate rule) |
| BW-ADDONS-LINKED | Brood War add-on linking in the unit data; StarCraft II add-ons work differently and are not pre-linked |

## Process rules for campaigns, ladder maps and custom content

### SC2-CAMPAIGN-OUTLINE-FIRST: A campaign outline comes before any chapter
- **Rule:** A request for a mission, a random mission or a new campaign starts with a written outline of the WHOLE campaign (premise, cast, campaign rules, chapter list with place, tileset, size, duration, mission type and pressure source). Then one chapter is chosen: at random, with the roll recorded, when a random mission was asked for; otherwise the chapter named by the user.
- **Why:** A mission built without its place in a campaign repeats patterns and leaves story gaps between chapters.
- **Verify:** `campaigns/<campaign>/outline.md` and the roll record exist before the chapter design note.
- **Enforcement:** manual - the reviewer checks that the outline predates the chapter note.

### SC2-LADDER-CURRENT-POOL: Ladder maps follow the current pool, one at a time
- **Rule:** Ladder maps are modelled on the CURRENT ladder map pool: measure it first (route widths, outline, base layout, doodad density), then build one ladder map at a time in high quality, using everything already learned.
- **Why:** Maps modelled on older or unmeasured layouts had black terrain patches and routes that felt far too narrow.
- **Verify:** The design brief names the pool and the measured bands used; manual.
- **Enforcement:** manual - reviewed in the design brief and self-review.

### SC2-CUSTOM-CONTENT-FREELY: Custom units, abilities and models are allowed and wanted
- **Rule:** Campaign missions may freely use custom units, buildings, heroes and abilities, and custom models, either imported or composed in the editor from existing models through actors and attachments. Each custom object has one clear role, a fitting look, and is announced if it is unlocked during a mission. The library writes custom units, abilities, effects, buffs, buttons and editor-composed models (`sc2forge.custom`, `docs/api.md`); imports are not supported yet. Editor loading is unverified until the owner opens a map.
- **Why:** Missions that use only stock content look and play alike.
- **Verify:** Design note lines for role, visual plan and unlock; check `custom_content` for the data links; the rest manual.
- **Enforcement:** partial - checks: `custom_content` (links, strings, icons, hotkeys, energy); role, visual plan and unlock announcement are reviewed in the design note and self-review.
