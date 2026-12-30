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
BRIEFING: <what the opening shows and says, in order>

## Pacing (missions)
TARGET_DURATION: <minutes on Normal and a time budget per objective, e.g. 18 minutes on Normal, 6 per phase>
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
STORY_PLAN: <intro cinematic: shots, scripted action, lines; reactions during play; outro, in short>
SIGNATURE_MECHANICS: <the mechanics that define this mission, comma separated, e.g. enemy drops, area field, timed hold, escort; "none">
PREVIOUS_MISSION_BRIEF: <repo-relative path of the previous chapter's Design_Brief.md, or "none (first chapter)">
MECHANIC_REPEAT: <only when a signature mechanic of the previous chapter returns: <family> :: <story reason, 40+ characters>; else leave out>
AI_PLAN: P<n> :: <expand | rebuild | static | static_waves> :: <story and gameplay reason, 25+ characters>   (one line per computer or scripted player)
KEY_TARGETS: <unit> :: <destroyable-early | invulnerable-until-<phase>> :: <why / consequence or reward>   (one line per key enemy unit; destroyable early is preferred)

## Layout
MISSION_TYPE: <base | hero | infiltration | cave>
AIR_BLOCKERS: <only cave missions with air units: where and how air paths are blocked :: reason>
START_ROUTES: <only if a hero mission starts on more than one route: n :: reason>   (one word, optionally ` :: reason`; base = a mission with a base and economy, the default; hero, infiltration and cave = a small squad or hero, no base, judged by MIS-HERO-01..09; they need the NO_BASE line below)
NO_BASE: <only for hero, infiltration, cave: reason of at least 8 words why the player has no base; else leave out>
START_SETUP: <what the player starts with and why>
START_FORCES_WHY: <only when the player starts with more than 26 army supply (Blizzard p75): the story reason; else leave out>
TECH_STACK: <exactly one: multiplayer | liberty_campaign | vsf_mod> :: <why> :: <units missing from it and how they are cloned into the map data>
BASES: <player bases, enemy main, enemy expansions/outposts>
TERRAIN_PLAN: <cliff levels used, ramps, chokes, landmarks>

## Unit test plan
UNIT_TEST_LAYOUT: <summary area and compact result area: positions, sizes and spacing; or the in-game screenshot used to verify them> (GEN-TEST-09)
UNIT_TEST_LANES: <parallel isolated lanes and their separation; staged batches or separate test players for checks that change player-wide state> (GEN-TEST-10)
UNIT_TEST_RUNTIME: <expected total runtime of the unit test> (GEN-TEST-10)

## Exceptions
<!-- Only real, map-specific reasons. Format: RULE_OK: <rule id> - <reason naming places of this map>. At most 3. -->
