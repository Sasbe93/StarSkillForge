# Design brief - fixture (selftest only)
MAP_KIND: mission
TITLE: Selftest Fixture Basin
TILESET: Agria
PREMISE: A Protoss guard post holds a farming basin while a Terran raider camp expands from the south-east plateau.
CHARACTERS: Fixture Speaker - guard captain - patient - hold the basin - distrusts the farmers
ANTAGONIST: Raider chief Varn, who wants the basin's gas for his fleet
VOICE_CAST: Fixture Speaker=am_michael
SPEAKERS: Fixture Speaker :: race=protoss :: faction=nerazim :: importance=major :: portrait=DarkTemplar :: intro=briefing:the fixture speaker opens the briefing and names the basin
BRIEFING: Fixture Speaker explains the raid at second 0 while the objective appears
TARGET_DURATION: 15 minutes on Normal, about five minutes per phase
POWER_BUDGET: player 12 probes and a nexus vs enemy 12 SCVs and a command center with Harder AI; minute 10 even armies
FIRST_CONTACT: 4:00 :: Terran marines come through the central ramps :: objective 10:00
WAVES: none, the melee AI attacks on its own
DIFFICULTY_TABLE: Easy AI 3 scale 70, Normal AI 5 scale 100, Hard AI 6 scale 130, Brutal AI 7 scale 160
PREVIOUS_MAPS: none (first map)
MAIN_PATTERN: hold
SIDE_PATTERN: none
VARIETY: first map of the fixture set, a hold mission on an Agria basin; previous main patterns: none
SYSTEM_VALUE: Sensor watch post :: protect the flank post vs fall back to the basin :: keeps early radar warning on the central ramps :: raiders hit the basin with less reaction time
RESCUE_BUDGET: 0 :: none :: fixture hold mission with no rescuable units
CHOICE_INTEGRITY: Hold the basin vs break the raider main :: bypassable? yes, knocking out the command center ends early around 10:00 :: intended; dialogue accepts breaking the raiders or holding out
MAIN_BASE_RESERVE: 14000 :: 8 mineral patches (9000 minerals) and 2 vespene geysers (5000 gas) :: sustains steady Protoss defenders for 15 minutes
START_SETUP: a nexus with 12 probes on the north-west plateau
BASES: player main, enemy main, two free expansions on the flanks
TERRAIN_PLAN: three cliff levels, four ramps, a central hill and two high rocks
SIGNATURE_MECHANICS: area field, timed hold
PREVIOUS_MISSION_BRIEF: none (first chapter)
AI_PLAN: P2 :: expand :: The raiders have a camp and want the free flank basins for their gas, so the AI settles them and the player must contest them
AI_PLAN: P3 :: static :: The watch post only holds its sensor tower; a fixed garrison with no economy, so no AI that could grow
TECH_LEVEL: mid :: stand-alone :: the fixture withholds the Stargate and everything behind it, so the top tier stays out of reach
LOADING_ART: new generated art for this mission :: guard post over the basin at dawn :: composition/colors distinct from the previous chapter: first chapter, low horizon in teal and gold
MODEL_PROVENANCE: VSF_FixtureWarden :: new :: composed Sentry fragments :: halo silhouette differs from sibling and previous custom objects
