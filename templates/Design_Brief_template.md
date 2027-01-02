# Design brief - <map name>

<!-- Required fields are the lines `KEY: value`. tools/checks/check_design_brief.py reads them.
     Replace every <...>. Delete nothing. Write in English. -->

MAP_KIND: <mission | ladder>
TITLE: <in-game title>
TILESET: <e.g. MarSara, Char, Agria, Shakuras, Korhal ...>

## Story and characters (missions)
PREMISE: <two to four sentences: who, where, why now>
CHARACTERS: <name - role - trait - goal - flaw; one per character, separated by ";">
ANTAGONIST: <named enemy leader and what they want>
VOICE_CAST: <character=voice id; ...>
SPEAKERS: <name> :: race=<terran|protoss|zerg|hybrid|xel'naga|neutral> :: faction=<faction or -> :: importance=<major|recurring|minor> :: portrait=<unit type> :: intro=<dialogue:<line id>|visual:<beat>|objective:<beat>|briefing:<beat>|previous:<where introduced>|none> :: gender=<female|male> :: voice=<tts voice id> :: age=<young|adult|old|ancient> :: role=<character role> :: fx=<protoss|zerg|terran-radio|none>   (one line per dialogue speaker, MIS-VOICE-06/07; voice gender and fx fit gender and race, the portrait unit's race/faction must match the character, major/recurring speakers are introduced at or before their first line, minor extras speak 1-2 lines; the same fields go into MapProject.speaker(..., race=, faction=, importance=, intro=, age=, role=, fx=))
SPEAKER_PORTRAIT_OK: <only for a deliberate, story-explained portrait/race mismatch: speaker name> :: <story reason, 25+ characters; else leave out>
BRIEFING: <what the opening shows and says, in order>
LOADING_ART: <new generated art for this mission :: subject showing characters/place/objective :: composition/colors distinct from the previous chapter: how it differs; fresh art per mission is the default (MIS-SD-05)>
LOADING_ART_REUSE: <only when reusing a previous mission's loading image because it fits the story: previous mission :: story-fit justification, 40+ characters; else leave out> (MIS-SD-05)

## Pacing (missions)
TARGET_DURATION: <minutes on Normal and a time budget per objective, e.g. 18 minutes on Normal, 6 per phase>
MAP_SIZE: <W>x<H of the shipped map, must match the manifest size> (MIS-DUR-01)
ESTIMATED_DURATION: <lo>-<hi> min (campaign norm 20-30; DURATION_EXCEPTION: <reason> only for over 30)> (MIS-DUR-01)
DURATION_EVIDENCE: route_units=<total objective route length in map units> objective_speed=<objective unit speed in units/s> travel_min=<route_units/objective_speed/60> event_min=<scripted event minutes, or hold_min=<hold minutes>> combat_min=<combat minutes; components sum inside ESTIMATED_DURATION and to at least 20> (MIS-DUR-01)
ABILITY_EVENTS: <ability/mechanic id> :: <event purpose>; <second distinct id> :: <event purpose>; <third distinct id, or id marker=<script token>> :: <event purpose> (MIS-DUR-01)
POWER_BUDGET: <player start (workers, army supply, buildings) vs enemy start; and expected at minute 10>
FIRST_CONTACT: <time, e.g. 4:00> :: <what the first fight is> :: objective <earliest time the first required objective can be completed with everything the player has>
WAVES: <time and source of each scripted wave on Normal>
DIFFICULTY_TABLE: <what changes on Easy / Normal / Hard / Brutal (AI level, wave size, timers)>

## Variety
PREVIOUS_MAPS: <the previous two maps of this campaign or project, or "none (first map)">
MAIN_PATTERN: <e.g. hold, escort, destroy base, reach, collect, defend points, infiltration>
SIDE_PATTERN: <e.g. rescue, capture, secret, ally, none>
VARIETY: <how this map differs from the previous two in main and side pattern and layout>
SYSTEM_VALUE: <system or key building> :: <decision it creates> :: <concrete benefit> :: <what happens if ignored>
RESCUE_BUDGET: <total rescuable unit count> :: <total value> :: <why that many (or 0 :: none :: reason)>
CHOICE_INTEGRITY: <claimed choice or twist> :: <bypassable? yes/no and how> :: <intended? dialogue and objectives agree?>
MAIN_BASE_RESERVE: <total minerals+gas number> :: <breakdown per field/geyser and why that number>
MAIN_BASE_RESOURCES: <only when the player's main base intentionally has 3+ vespene geysers (incl. Rich): reason in 4+ words; else leave out>

## Story delivery, mechanics and enemy AI (missions)
STORY_PLAN: <intro cinematic: shots, at least 4 scripted actions showing the threat acting, lines; reactions during play; outro, in short> (MIS-STORY-03)
SIGNATURE_MECHANICS: <the mechanics that define this mission, comma separated, e.g. enemy drops, area field, timed hold, escort; "none">
PREVIOUS_MISSION_BRIEF: <repo-relative path of the previous chapter's Design_Brief.md, or "none (first chapter)">
PREVIOUS_MISSION_MAP: <path of the previous chapter's .SC2Map for loading-art/model reuse comparison, or "none (first chapter)"; else leave out> (MIS-SD-05, MIS-CUSTOM-07)
MECHANIC_REPEAT: <only when a signature mechanic of the previous chapter returns: <family> :: <story reason, 40+ characters>; else leave out>
AI_PLAN: P<n> :: <expand | rebuild | static | static_waves> :: <story and gameplay reason, 25+ characters>   (one line per computer or scripted player)
AI_TIMELINE: <offline attack and retreat simulation: scenarios, retreats and destroyed targets> (GEN-AI-SIM-01)
PLOT_LOGIC: <target> :: <cause/origin> :: <visible effect shown acting> :: <consequence of removal/completion>   (one line per key target, MIS-PLOT-01)
KEY_TARGETS: <unit> :: <destroyable-early | invulnerable-until-<phase>> :: <why / consequence or reward>   (one line per key enemy unit; destroyable early is preferred)

## Layout
MISSION_TYPE: <base | hero | infiltration | cave>
AIR_BLOCKERS: <only cave missions with air units: where and how air paths are blocked :: reason>
START_ROUTES: <only if a hero mission starts on more than one route: n :: reason>   (one word, optionally ` :: reason`; base = a mission with a base and economy, the default; hero, infiltration and cave = a small squad or hero, no base, judged by MIS-HERO-01..09; they need the NO_BASE line below)
NO_BASE: <only for hero, infiltration, cave: reason of at least 8 words why the player has no base; else leave out>
START_SETUP: <what the player starts with and why>
START_RESOURCES: <only when starting minerals/gas differ from the melee default 50/0: <minerals>/<gas> :: <reason>, matching the script exactly; else leave out> (MIS-START-02)
START_FORCES_WHY: <only when the player starts with more than 26 army supply (Blizzard p75): the story reason; else leave out>
TECH_STACK: <exactly one: multiplayer | liberty_campaign | vsf_mod> :: <why> :: <units missing from it and how they are cloned into the map data>
BASES: <player bases, enemy main, enemy expansions/outposts>
TERRAIN_PLAN: <cliff levels used, ramps, chokes, landmarks>
PLACES: <5+ named places separated by semicolons, each with landmark/route/base identity; terrain reads as these places, not scattered decoration> (GEN-DOOD-04)

## Unit test plan
UNIT_TEST_LAYOUT: <summary area and compact result area: positions, sizes and spacing; or the in-game screenshot used to verify them> (GEN-TEST-09)
UNIT_TEST_LANES: <parallel isolated lanes and their separation; staged batches or separate test players for checks that change player-wide state> (GEN-TEST-10)
MISSION_TEST_RUN: <test map file beside the mission; ships inside the delivery ZIP> :: <purpose: fully automated MainRun, black spoiler screen toggled by the bare -spoiler command alone (first use reveals, second re-hides), opening cover, do-nothing phase, objective flow, every event and dialogue beat, waves, victory only after positive completion, defeat only under its stated condition> (MIS-TEST-01)
UNIT_TEST_RUNTIME: <expected total runtime of the unit test> (GEN-TEST-10)

## Command cards, building morphs and model variants
COMMAND_CARDS: <visible buttons per player or hero for each shared command card, ordered by tech tier; declare hidden or visible buttons with COMMAND_CARD_HIDDEN / COMMAND_CARD_VISIBLE> (GEN-UI-02) Production and construction buttons: balanced block over the first two rows.
BUILDING_MORPH_VISUALS: <each building morph and the cocoon or morph animation shown while it runs> (GEN-MORPH-03)
MODEL_VARIANTS: <each variant of a stock object, the stock namesake model it uses, and the side-by-side preview with the namesake and siblings> (GEN-COMPOSE-10)
MODEL_PREVIEWS: <preview render engine and lighting, render sanity check result, and right-facing icons and wireframes compared with stock images> (GEN-RENDER-01, GEN-ICON-FACING-01)
PORTRAIT_CREATION_ROUTES: <for each flipbook/video portrait: options offered to the user, chosen still route, chosen video route or hybrid; approved still and loop method; measured loop seam and motion, audio removal and visual review> (GEN-PORTRAIT-40, GEN-PORTRAIT-36..39)
PLACEMENT_MODELS: <optional: composed buildings and the merged model their placement ghost uses, or the documented difference> (GEN-COMPOSE-11)
RANGE_INDICATORS: <optional: each custom range indicator, the structures it belongs to and when it is shown> (GEN-RANGE-01)
RANGE_INDICATOR_STOCK: <actor> | <stock indicator> :: <reason why this indicator matches the stock one> (GEN-RANGE-01)
RANGE_INDICATOR_PUBLIC: <actor> :: <reason why every player must see this alarm ring> (GEN-RANGE-01)
BURROW_LOOK: <optional: which part remains visible while burrowed and the stock model used for comparison> (GEN-MODEL-BURROW-01)
MODE_ASYMMETRY: <optional: model asset path> | <left bone>/<right bone> :: <reason for a designed asymmetry such as mutation or damage> (GEN-MODEL-SYMMETRY-01)

## AI saturation and allied movement
AI_SATURATION: <mineral and gas worker limits per base, transfer to expansions, and worker production when all bases are saturated> (GEN-AI-24)
AI_ATTACK_LIVENESS: <gathering and defense timeouts, superiority and supply-cap launch, retarget and scouting order> (GEN-AI-26)
AI_EXPANSION: <stock town locations or cached resource-cluster solver for AI expansions; footprint, resource gap, occupancy and fallback> (GEN-AI-25)
AI_RESEARCH: <weapon, armor and unit upgrades the AI researches for its units, research buildings and technology requirements> (GEN-AI-27)
AI_TIMED_LIFE: <timed-life combat units the AI can spawn and how they attack immediately, independently of waves, rallies and defense> (GEN-AI-28)
ALLIED_MOVEMENT: <how allied players push each other, and any scripted move-aside for idle units; or none> (MIS-TEAM-02)
PRODUCTION: <producer command for each custom unit, building and morph; one REPLACES: <custom unit> :: <stock unit> line per replaced stock unit; PRODUCE_OK: <unit> :: <reason> only for units intentionally placed or scripted> (GEN-PROD-01)

PASSIVE_ABILITIES: <passive abilities per unit and their Row 1 buttons; declare each hidden passive with PASSIVE_ABILITY if needed> (GEN-UI-03) PASSIVE_OK only for genuine, documented intent. Include custom upgrades and scripted traits.
MODEL_PROVENANCE: <one line per custom unit/structure with a model: unit id :: new|reused :: source/base/file :: similarity judgement vs the previous mission and sibling custom objects; a new model per object is the default> (MIS-CUSTOM-07)
MODEL_REUSE: <only for a reused model look that fits the story: unit id :: reused from :: story-fit justification, 40+ characters; else leave out> (MIS-CUSTOM-07)
MODEL_SOURCE: <allowed sources the user picked, multi-select: stock|reimported-composed|reimported-optimized|external|new|all|your-choice, comma-separated> :: <reason> (GEN-ASK-MODEL-SOURCE; ask before building own campaign/mission content)
CUSTOM_ASSETS: <own button icon, wireframe, group icon, portrait, responses and death sound per custom unit or building; CUSTOM_ASSET_OK only for genuine, documented intent> (GEN-ASSET-01)
DAMAGE_DISPLAY: <damage from behaviours, periodic effects or abilities and the display-only weapons that show it> (GEN-UI-04)

## Exceptions
<!-- Only real, map-specific reasons. Format: RULE_OK: <rule id> - <reason naming places of this map>. At most 3. -->

## Decisions before building
SKETCH_CHOICE: <direct|sketch|delegated-direct|delegated-sketch|existing> :: <user decision, or layout risk for a delegated decision; for a sketch also how the user approved it>
> Only for an ambiguous request, record each clarification:
> CLARIFIED_SCOPE: <ambiguous request> :: <chosen referent and scope> :: <user answer or your choice>
> Only when a sketch was chosen, add the following lines. Use the actual legend entries of the drawn sketch.
> SKETCH_LEGEND: walls = <symbol>; elevation = <symbols>; impassable water = <symbol>; shallow walkable water = <symbol>; gorges = <symbol>; ramps = <symbol>
> SKETCH_LAYOUT: main route = <places>; choices and shortcuts = <alternatives or none>; chambers = <places>; objectives and gates = <positions>
> SKETCH_EXTRAS: <mission-design extras, or none>
> SKETCH_ROUTE: <route name> :: <terrain> > <terrain> > <terrain>

> SKETCH_ARMS: <measured separation and shortcut share where arms run close, or none: reason>

## Chambers, ability gates and creep (when the mission has them)
> CHAMBER: <descriptive name> :: <region or x0,y0,x1,y1> :: <composition of doodads>
> ABILITY_GATE: <name> :: <region or x0,y0,x1,y1> :: <ability> :: <protected|destruction> :: <how it opens and blends into scenery>
> ABILITY_CORE: <ability> :: <only when this ability is the central mechanic of the mission>
> CREEP_REMOVAL: <ability> :: <Galaxy function>
