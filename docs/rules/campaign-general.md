# Game-independent rules (all campaigns)

Rules that hold for every campaign the owner builds (Warcraft III, StarCraft: Brood War, StarCraft II), stated by him as general or stated without a game restriction. Game-specific rules are in the other files here.

Each rule has a stable ID, the rule, **why** it exists (the concrete failure in an earlier map that caused it), how to
**verify** it, and its **enforcement**: `automated` (a check fails the map), `partial` (a check covers part, the rest is
your judgement) or `manual` (no tool can judge it; answer it in the design note and self-review). The rule-to-check
table is `data/rules.json`; the `rules_traceability` check (`python3 tools/checks/check_repo_clean.py`) keeps both in sync.

### GEN-BUILD-ONLY-WHAT-WAS-ASKED: Build what was asked, do not invent extras

- **Rule:** Implement the requested mission, mechanic or change and nothing on top of it. No extra mechanics, set pieces or systems the user did not ask for and the outline does not need (an "abandoned burning base" for flavour, a bonus minigame, a new resource). If you think something is missing, propose it in your report instead of building it.
- **Why:** A mission got an unrequested burning abandoned command center as decoration with its own trigger logic; the reviewer rejected it as noise that had nothing to do with the request.
- **Verify:** Design note lists each mechanic with its source (request, outline, or a rule here). Reviewer reads the list.
- **Enforcement:** manual

### GEN-RULE-LEVELS: Four rule levels and exceptions with reasons

- **Rule:** Rules come in four levels with this precedence: fixed rules (always) > mission design (a per-mission deviation, written with its reason in the design note) > campaign rules (optional, chosen per campaign, listed in the campaign's design note) > classic standards (Blizzard campaign defaults). Every deviation from a classic standard is a named exception line with a concrete reason of at least four words of its own.
- **Why:** Agents silenced checks with exception lines like "INCOME_OK: by design" and copied other maps' exception lines.
- **Verify:** The gate refuses thin or placeholder exception reasons and lists every exception in its report.
- **Enforcement:** automated - checks: `exceptions`

### GEN-DECIDE-AND-DEFEND: Decide design details yourself, defend sound designs

- **Rule:** Choose settings, mechanics, models, effect units and other implementation details yourself and build them; do not hand the user a menu of options. When a well-founded design is questioned, explain why it is right before offering to change it. Ask only when the request itself is ambiguous (for example which mission is meant).
- **Why:** Asking the user to pick every option slowed work down; once an intended, correct design was changed only because the user had misread it.
- **Verify:** Report shows decisions made and their reasons; no open "which do you prefer" lists.
- **Enforcement:** manual

### GEN-MEMORABLE-CHARACTERS: Memorable characters with traits, goals and flaws

- **Rule:** Every campaign needs characters with unique traits, a goal, a flaw or inner conflict, and moments that reveal who they are (dialogue, banter, choices, conflict between characters). Mix temperaments across the cast. Audible tics or running gags only for humorous characters or a humorous campaign; otherwise subtle habits. Characters can also stand out through spite, arrogance, loyalty, fear, ambition.
- **Why:** Early campaigns had interchangeable speakers who only stated objectives; the reviewer could not tell them apart.
- **Verify:** Design note "## Characters" section with trait/goal/weakness per character; checked for presence, quality is manual.
- **Enforcement:** partial - checks: `design_brief`

### GEN-NO-LARGE-EMPTY-AREAS: No large empty areas

- **Rule:** An area of about a quarter of the map or more without enemies or content should be rare. Fill large regions with enemy bases, outposts, units, creep camps (WC3), story-relevant scenes or something worth exploring. Every reachable region needs a reason to go there.
- **Why:** Several maps had big empty fields between start and objective; the reviewer called them dull and lifeless.
- **Verify:** Quarter/region emptiness checks; then look at the preview yourself.
- **Enforcement:** partial - checks: `empty_areas`

### GEN-DIALOGUE-MATCHES-MAP: Dialogue matches what is on the map

- **Rule:** Every unit, building, place or direction mentioned in dialogue, quest or objective text must really exist and be where the text says. Cross-check dialogue against placement before delivery.
- **Why:** Lines mentioned traders, a battle and a lab that were not on the map, or were in another direction.
- **Verify:** Mention checks compare named objects with placed objects; directions are manual.
- **Enforcement:** manual

### GEN-MENTIONED-EVENTS-HAPPEN: Announced events happen visibly

- **Rule:** An event announced in dialogue, a transmission, quest or timer text (a battle, fog, a flood, a retreat, an arrival) must actually happen on the map where the player can see it.
- **Why:** A transmission described an ongoing battle the player never saw; a quest promised mist that never appeared.
- **Verify:** Announced-event checks look for the matching effect or trigger; whether it is visible is manual.
- **Enforcement:** manual

### GEN-PREPLACE-WHAT-EXISTS: Things that exist in the world are pre-placed

- **Rule:** Prisons, labs, bases and other objects that logically exist are on the map from the start. Spawning by trigger is only for things that actually arrive (drops, reinforcements through a gate, a summon) and always with a visible source.
- **Why:** A containment lab appeared out of nowhere when a dialogue mentioned it.
- **Verify:** Spawn-origin checks flag creation of buildings and units without a visible source; review spawns in the design note.
- **Enforcement:** manual

### GEN-SPAWNS-FEW-STAGGERED: Trigger spawns: few, staggered, justified

- **Rule:** Avoid creating many units by trigger. Big waves come from real producing enemy bases. Trigger spawns are allowed when done skilfully: small groups one after another, at spots with verified free space, each with a visible reason (cave, portal, drop ship, nydus, map edge road). Alarm or wave spawns have a hard cap.
- **Why:** Maps dumped large unit blobs out of empty ground at once; units also appeared stacked on blocked cells.
- **Verify:** Spawn cap and origin checks.
- **Enforcement:** manual

### GEN-SUPPLY-HEADROOM: Start with enough supply and a little headroom

- **Rule:** At mission start the player has supply for every starting unit plus some headroom (pre-placed depots, pylons, overlords, farms), but only moderately above the used supply (about 23 used -> cap about 30, not 60). Starting short of supply only when the story and mission design call for it.
- **Why:** One mission started over the cap so nothing could be trained; another started with 60 cap at 23 used, which removed all economy decisions.
- **Verify:** Start-food / start-setup checks compute used vs cap.
- **Enforcement:** automated - checks: `start_supply`

### GEN-RESOURCES-BACK-TO-WALL: Resources sit with their backs to a wall

- **Rule:** Mineral fields, geysers, gold mines and harvest trees normally have their backs against cliffs, water or dense doodads, never free-standing in open ground. The backing element varies per site and fits the terrain. Every resource sits on walkable, buildable ground inside the playable area and is harvestable from a base spot.
- **Why:** Mineral lines floated in open ground; a geyser sat on a doodad and could not be built on; minerals below the playable edge could not be mined, which made an optional objective impossible.
- **Verify:** Resource ground and backing checks; look at each base in the preview.
- **Enforcement:** manual

### GEN-ENEMY-HAS-OUTPOSTS: Enemies own more than one base

- **Rule:** Enemy factions normally have expansions, outposts or extra bases besides their main base, even in early missions, unless the mission design deliberately says otherwise. In later missions enemy forces are spread over several bases across the map.
- **Why:** Missions with one weak enemy base were finished long before any pressure built up.
- **Verify:** Design note ROSTER/base list; enemy-base-pressure checks count independent pressure sources.
- **Enforcement:** partial - checks: `ai_players`

### GEN-ORGANIC-MAP-EDGES: Map edges are varied, plausible landscape

- **Rule:** Edges mix forest, cliffs, water, mountains (fitting the tileset) and continue the landscape; never one uniform ring or straight seam. They need not be closed: plausible openings such as roads leading out are welcome. Rivers flow in from and out of the edge, never dead-end at trees or rocks.
- **Why:** Maps were boxed in by a single tree wall or straight cliff band; a river ended in a wall of rocks.
- **Verify:** Edge checks measure variety and tree-wall share; look at the preview.
- **Enforcement:** manual

### GEN-TARGET-DURATION-AND-THREAT-BUDGET: Planned duration drives the threat budget

- **Rule:** Every mission declares TARGET_DURATION with a per-objective budget. Threats scale with it: about one encounter or wave every 1-2 minutes; rescue/reach/escort paths have at least two threat sites; survive phases get a wave every 1-2 minutes from more than one direction; the main objective cannot be completed before the first threat. Judge every objective by tracing the real map path (route, waves, travel time).
- **Why:** Missions ended after a short, safe walk; a hold objective was finished before the first wave arrived.
- **Verify:** Objective-path checks trace routes and count encounters against the budget.
- **Enforcement:** partial - checks: `design_brief`

### GEN-FIRST-CONTACT-BEFORE-COMPLETION: First contact before the main objective can be done

- **Rule:** The player meets real opposition before the main objective can be completed. A main objective that can be finished without one fight is a design fault, not a fast mission.
- **Why:** A relay-activation objective was complete about 80 seconds before the first wave even spawned.
- **Verify:** Design brief line FIRST_CONTACT (gate); objective-path checks.
- **Enforcement:** automated - checks: `design_brief`

### GEN-RESCUE-NOT-DEFAULT: Rescue and prisoner quests are not a default

- **Rule:** Prisoner and rescue objectives are mission design, used only when the story truly needs them.
- **Why:** Rescue quests appeared in mission after mission and became predictable.
- **Verify:** Side-objective variety across the campaign.
- **Enforcement:** manual

### GEN-CLEAR-OBJECTIVES: Objectives are unambiguous and changes are announced

- **Rule:** Objectives are always unambiguous. Whenever they change mid-mission, show a clear in-game notice (message, sound, ping) so the player does not have to open the objectives screen.
- **Why:** Players missed new objectives that were only written into the log.
- **Verify:** Quest message checks (WC3); objective change triggers are reviewed in the opening review (BW).
- **Enforcement:** manual

### GEN-DESTROYED-BUILDINGS-DIE: Destroyed buildings die, they are not removed

- **Rule:** Buildings destroyed by script die normally (kill), never silent removal, so they do not stay on the map or in the fog as ghost "last seen" buildings.
- **Why:** Removed buildings lingered in the fog of war as if they still stood.
- **Verify:** Script review.
- **Enforcement:** manual

### GEN-ORGANIC-REWARDS: Rewards follow from the story

- **Rule:** A quest reward is something that makes sense in the mission's story (a guarded cache, a grateful ally, a captured base, a recovered weapon), never flat money for killing three bandits. Resources are fine when the objective really yields them. Every reward has a REWARD_WHY line. Rewards match the effort: hard optionals deserve strong rewards.
- **Why:** Optional objectives paid "+300 minerals" for destroying a nydus canal; two plain units for a hard optional felt meagre.
- **Verify:** REWARD_WHY lines checked; weight vs effort answered in the self-review.
- **Enforcement:** manual

### GEN-NO-SPOILERS-IN-OBJECTIVES: Quest text never reveals rewards or boss mechanics

- **Rule:** Quest and objective text never names the reward in advance ("reward: 300 gold"), and never spoils boss mechanics. Rewards stay a surprise; describe them vaguely at most.
- **Why:** Quest texts listed the exact reward item and gold, and a quest description explained the boss's phases.
- **Verify:** Grep quest/objective strings for "reward", amounts and item names before delivery.
- **Enforcement:** partial - checks: `objective_text`

### GEN-OPTIONAL-REVEALED-DURING-PLAY: Optional objectives appear during play

- **Rule:** Optional objectives are revealed during the mission through a fitting event (discovering a place or character, a character mentioning it) after some play time, not at mission start, and then added to the objectives list as a short line. Hint them before the player reaches the place.
- **Why:** Side quests were dumped on the player during the intro, all at once.
- **Verify:** Quest-reveal timing checks.
- **Enforcement:** manual

### GEN-OBJECTIVE-CLEANUP: Finished objectives clean up their hints

- **Rule:** Once an objective is completed, its on-screen hint, counter, info text or objective line is updated or removed.
- **Why:** An info text about a finished objective stayed on screen for the rest of the mission.
- **Verify:** Progress-display cleanup checks.
- **Enforcement:** manual

### GEN-VARY-QUEST-STRUCTURE: Vary objective structure and type

- **Rule:** Do not default to one main quest plus two side quests. Vary per mission: several main objectives, 0-3+ side quests, objectives added or changed mid-mission. Main objectives vary too (hold, escort, rescue, retrieve, stealth, stop a ritual, capture points, assassinate, escape); base destruction only when the story fits. Neighbouring missions use different objective types.
- **Why:** A campaign repeated "destroy three buildings within a time limit" in two neighbouring missions.
- **Verify:** Mission-type variety checks across the campaign folder (BW); manual in WC3.
- **Enforcement:** manual

### GEN-NO-ATTACK-WARNINGS: No attack warnings by default

- **Rule:** Default is no "enemy attack incoming" warnings and no announced attack timing. Use them only occasionally with an explicit design reason or as a deliberate campaign feature.
- **Why:** Every mission announced every wave; it removed tension and became a habit.
- **Verify:** Announcement checks flag attack-warning texts unless an ANNOUNCE_OK reason exists.
- **Enforcement:** manual

### GEN-VARIED-BASE-ELEVATION: Bases at normal or varied elevation

- **Rule:** Bases default to normal or varied elevation. A high-ground base with one narrow ramp only when the mission logic justifies it, and only occasionally per campaign.
- **Why:** Enemy bases sat on a raised plateau with one narrow passage in almost every mission.
- **Verify:** Base-elevation checks compare a base with its surroundings and earlier missions.
- **Enforcement:** manual

### GEN-VARY-INTRO-CONCEPTS: Vary intro concepts by story

- **Rule:** Do not always show the enemy base and then the player's base. Choose the intro per story (hero dialogue in the landscape, arrival, ongoing attack, flashback, enemy-only scene, minimal intro) and justify it in the design note.
- **Why:** Intros followed the same two-shot template in every mission.
- **Verify:** Design note intro line; manual.
- **Enforcement:** manual

### GEN-DIALOGUE-TIMING: Dialogue lines follow each other closely and never overlap

- **Rule:** At most about one second between spoken lines; interruptions follow immediately. Lines never overlap and are never cut off: the next line or a cinematic waits for the running line's real duration plus a short gap. Longer pauses only when someone afterwards schemes with the player.
- **Why:** Five-to-ten second gaps between speakers; a death line was cut off by the cinematic that started 0.5 s later.
- **Verify:** Dialogue gap checks (BW); voice delivery checks (WC3); timing review in the opening review.
- **Enforcement:** partial - checks: `voice`

### GEN-EXPLAIN-TIMERS-AND-HAZARDS: Every timer, special building and hazard is explained and marked

- **Rule:** Never show an unexplained countdown or mechanic building. Each visible timer and special building has a clearly announced purpose. Hazard zones and important areas are marked in the play area itself (visible effects, warning text with sound, an all-clear notice), not only on the minimap.
- **Why:** A countdown ran with no explanation; a hazard zone existed only as a minimap ping the player never watched.
- **Verify:** Countdown and mechanic-reason checks; visibility is manual.
- **Enforcement:** manual

### GEN-TIMER-EXPIRY-ACTS: A timer that runs out does what it announced

- **Rule:** Every visible timer's expiry triggers its announced effect promptly and noticeably. Every loss countdown has a visible timer window with the remaining time. Test timer expiry before delivery.
- **Why:** A timer reached zero and nothing happened; a loss condition ran without any visible countdown.
- **Verify:** Countdown checks.
- **Enforcement:** manual

### GEN-CHOICE-BEACON-COLORS: Choice beacons use distinct colours

- **Rule:** Choice beacons or signals use one distinct colour per option (StarCraft campaign standard), are reachable, and the text names which colour means which choice.
- **Why:** Two beacons looked identical and the text did not say which was which.
- **Verify:** Manual: walk to each beacon; read the text.
- **Enforcement:** manual

### GEN-NO-DEAD-SPEAKERS: Dead characters do not speak

- **Rule:** Dialogue never comes from a dead speaker. Use story units or unit-type transmissions, revive or protect the hero, or branch the lines, as Blizzard did.
- **Why:** A character killed earlier kept delivering lines.
- **Verify:** Dead-speaker check (WC3); manual elsewhere.
- **Enforcement:** manual

### GEN-TEST-EVERY-INSTANCE: Test every instance of a scripted mechanic

- **Rule:** Each scripted mechanic is tested per instance (every cage, prisoner, beacon, gate), not only the first of several identical objects.
- **Why:** The first cage worked; the others released nothing.
- **Verify:** Self-review question on per-instance testing; trigger test maps where available.
- **Enforcement:** manual

### GEN-PLAUSIBLE-HAZARDS: Hazards are plausible and deal real damage

- **Rule:** Think through who a map-wide hazard affects: natural hazards hit every faction in the zone unless the story explains an exception. Damage is real damage; never implement damage by setting HP to a percentage (that heals units already below it). Claimed traits (e.g. frost immunity) are shown in game.
- **Why:** A frost hazard set units to a fixed HP percentage and healed the badly hurt ones.
- **Verify:** HP-setting check (BW); manual review of hazard scripts.
- **Enforcement:** manual

### GEN-UNITS-HAVE-A-PURPOSE: Every new unit has a visible purpose, explained on first sight

- **Rule:** Every new custom unit has a clear gameplay purpose (attack, abilities, or an obvious role explained in its tooltip). When a special unit or mechanic can be met before its explanation, the explanation triggers no later than the first sighting.
- **Why:** Inert units stood around with no apparent use; a mechanic was explained only at a far location.
- **Verify:** Unit tooltip/role checks (WC3). Brood War: SHOWCASE lines checked by tools/bw/check_showcase.py, which the gate does not run yet; run it yourself.
- **Enforcement:** manual

### GEN-ANTICIPATE-THE-PLAYER: Anticipate what a player will do

- **Rule:** Design for what a player would really do: kill a suspected traitor's assets early, fly or lift buildings to a target, burrow, teleport, walk around guards. Handle it in the design.
- **Why:** Objectives were cheesed by lifting a building and flying it to the target region.
- **Verify:** Objective-shortcut checks per player ability.
- **Enforcement:** manual

### GEN-NO-AIR-INDOORS: Air units only where plausible

- **Rule:** No air units in installation or indoor missions. Outdoor escape missions with enemy air need much stronger anti-air for the player. Check that every air unit's presence fits the plot.
- **Why:** A flying hero appeared in an indoor escape mission.
- **Verify:** Manual review of roster vs tileset.
- **Enforcement:** manual

### GEN-FACTION-COLOURS-AND-HEROES: Fixed faction colours, distinct hero colours, sturdy objectives

- **Rule:** Each faction keeps a fixed, fitting colour across the campaign; heroes stand out by colour; objective buildings are sturdy; plot-critical targets stay invulnerable until they are meant to be destroyed; allies share vision and fight actively; target locations are marked.
- **Why:** A plot-critical structure died before its scene; allies stood idle.
- **Verify:** Player colour checks; manual review.
- **Enforcement:** manual

### GEN-VARY-START-POSITION: Vary the player start position between missions

- **Rule:** The player does not always start at the bottom of the map; vary start positions across a campaign.
- **Why:** Every mission started bottom-left.
- **Verify:** Manual, compare with previous missions.
- **Enforcement:** manual

### GEN-MAP-LOOKS-DIFFERENT: Each mission looks clearly different from the previous one

- **Rule:** Each mission's whole map (layout, palette, doodad families, lighting, landmarks), not only the start layout, is clearly different from the previous mission. Never build on a reused or near-identical terrain base or terrain preset. Every map gets its own start layout.
- **Why:** Two chapters looked the same because the second chapter's terrain generator was copied from the first with only the seed changed.
- **Verify:** Design brief VARIETY_VS_PREVIOUS line (gate); manual comparison of previews.
- **Enforcement:** partial - checks: `design_brief`

### GEN-NON-SQUARE-OK: Map dimensions follow the mission

- **Rule:** Maps need not be square (128x96, 192x128 are welcome). Size follows content: a mission with few ideas gets a smaller, denser map; size generally grows with campaign progress.
- **Why:** A third mission was smaller than the first two without a reason.
- **Verify:** Manual.
- **Enforcement:** manual

### GEN-PRAISED-IDEA-NOT-COPIED: A praised idea is not copied into every mission

- **Rule:** When the user praises a mechanic, reuse it only occasionally and think fresh each time. Praise is not a template.
- **Why:** A praised energy-restoring structure started appearing in every following mission.
- **Verify:** Manual.
- **Enforcement:** manual

### GEN-FRESH-SIDE-QUESTS: Side quests are fresh and come from the story

- **Rule:** Side quests are varied and creative, thought up from each mission's story; never picked from a fixed list of used quest types. Optional objectives have a real, noticeable effect; units the player rescues or takes over matter later, ideally against enemies they counter.
- **Why:** A second energy structure as an optional was redundant because the first already did the job.
- **Verify:** Manual; side-objective variety check (BW).
- **Enforcement:** manual

### GEN-INTRODUCE-DESTRUCTIBLE-TARGETS: Notable destructible targets are introduced first

- **Rule:** A notable destructible structure (a temple in the map centre) is introduced in the briefing, objectives or dialogue before the player can find and destroy it, and destroying it has a clear, communicated consequence.
- **Why:** Players destroyed a central structure that had never been mentioned; nothing told them what it changed.
- **Verify:** Manual.
- **Enforcement:** manual

### GEN-STRAY-TILES: No stray terrain patches

- **Rule:** No random isolated terrain patches (a square of water in dirt, a lone tile of another texture) and no doodads or decals that show hard-edged square backgrounds. Scan for stray tiles and inspect close-ups before delivery.
- **Why:** An automated rectangle check passed, but the reviewer still found blocky square patches in the preview.
- **Verify:** Tile patch checks; then look at close-ups yourself.
- **Enforcement:** manual

### GEN-DOODADS-HAVE-A-STORY: Story-implying doodads need their people

- **Rule:** Campfires, tents and camps are justified by nearby units (neutral, creeps or enemies), never placed alone. Notable standalone doodads (pillars, statues, shrines, ruins) need a purpose: a camp, a quest location or a story object.
- **Why:** Lone tents and a single statue in an empty clearing made places feel random.
- **Verify:** Doodad purpose checks (WC3); manual (BW).
- **Enforcement:** manual

### GEN-SECOND-HERO-VIA-STORY: Extra heroes join through the main story

- **Rule:** Many missions give the player a second (sometimes third) hero introduced in a story-fitting way (joins, rescued, arrives mid-mission). Gaining a hero is never an optional side quest; it happens through the main storyline.
- **Why:** A second hero was hidden behind an optional quest most players skipped.
- **Verify:** Manual (design note heroes section).
- **Enforcement:** manual

### GEN-HERO-AND-INFILTRATION-MISSIONS: Sometimes hero or infiltration missions

- **Rule:** Chapters are sometimes hero missions or infiltration missions (no base, small squad, stealth) for variety. Whether a base-less mission has only heroes or heroes with units is decided per mission. Infiltration maps need a guided path with chokepoints, a hard cap on alarm spawns, and stealth for at most half of the chapter.
- **Why:** Campaigns that were only base building felt the same mission after mission.
- **Verify:** Manual.
- **Enforcement:** manual

### GEN-ESCORT-ROUTES-DANGEROUS: Escort and escape routes are traced and dangerous

- **Rule:** In escort, flee or route missions trace every route before building. The escort route is long and leads through dangerous ground so the player has to act; each escape route can be intercepted without breaking an enemy base and does not share the enemy wave corridor.
- **Why:** A 22-tile safe escort route needed no player action; an escape route ran straight between two enemy bases.
- **Verify:** Escort route checks.
- **Enforcement:** manual

### GEN-TECH-GROWS: Each mission unlocks more tech, campaign-style

- **Rule:** Tech follows the Blizzard campaign model: each mission unlocks a fitting tier with matching upgrades, more than the previous mission. Same tech only as justified mission design (a hero-only mission). Early missions restrict the tech tree to the chapter's level.
- **Why:** Two consecutive missions had identical tech; an early mission offered the full tree.
- **Verify:** Tech progression checks across the campaign folder.
- **Enforcement:** manual

### GEN-VOICE-DELIVERY-NOTES: Voice lines carry emotion and delivery notes

- **Rule:** Voiced lines need emotion, emphasis and natural pauses (one-word clauses are not rushed). Use the TTS engine's prosody options and always write delivery notes (emphasis words, pauses, emotion, tempo) into the dialogue script so better voice tools can use them later. Voice lines are louder than unit sounds.
- **Why:** Flat, rushed TTS lines; no notes for a later re-recording.
- **Verify:** Voice delivery markup checks.
- **Enforcement:** manual

### GEN-RESPECT-DELIVERED-AND-EDITED: Never redo delivered maps or overwrite the user's edits

- **Rule:** A new rule applies to future builds only. Never regenerate or rebuild a delivered map without the user's explicit OK; fixes that follow from test-run results the user sent are allowed. "Check this" means verify and report, not change. In maps the user edited, keep his resource amounts, tech settings, locations and layout exactly; unusual values are intentional.
- **Why:** A rebuild replaced the user's editor changes; a recentered location made a difficulty unselectable.
- **Verify:** Provenance check before changing a map; manual.
- **Enforcement:** partial - checks: `provenance`

### GEN-ASK-HOW-NEW-CONTENT-IS-TESTED: Ask how new content gets tested

- **Rule:** Whenever new or changed units, heroes, buildings or abilities are created — by the user or by the agent, standalone, for a race/mod, or inside a mission — proactively point out that the agent can provide a unit test map for the user to run, or test the content itself where it has the capability and the user's explicit permission to use their PC/game. Offer the choices (test map provided / agent tests itself / no test / agent's choice) before building, not only before building a mission. Without a test, say "not tested in game".
- **Why:** New units shipped untested and failed in the first playtest; scoping the offer to mission builds let standalone unit creation pass without it.
- **Verify:** Design note (or delivery note for standalone content) records the offer and the answer; manual.
- **Enforcement:** manual

### GEN-ASK-MODEL-SOURCE: Ask which model sources are acceptable

- **Rule:** When the user asks the agent to create its own campaign or mission (or other own content with custom units, heroes or structures), ask before building which model sources are acceptable, naming every fitting option as a multi-select question: in-game (stock) models; reimported models - meaning exactly: export the stock model(s) first, then adapt from the exported model, either rebuilding a new model from individual fragments of the exported model(s) (assembled, 'zusammenbasteln') or improving/optimizing the exported model yourself, and reimport the result as an own model file; actor attachments on a stock base and tint/scale changes are NOT reimported models; externally imported models (models published on the web by third parties, with licence and credits); and newly self-made models where supported. Multiple selections are allowed and "all of them" is itself an option; also offer a delegation option ("your choice") - if the user delegates, decide, record the choice and its reason, and do not ask again. Record the allowed sources as `MODEL_SOURCE: <stock|reimported-composed|reimported-optimized|external|new|all|your-choice, comma-separated> :: <reason>` in the design brief and name the source actually used per custom entity in the delivery report. If the user already named the allowed sources, follow them without asking again. If a chosen source is unavailable to the agent (capability, tool or licence), say so openly instead of silently downgrading to another source. This question is an exception to `GEN-DECIDE-AND-DEFEND`: model source is never silently chosen for own campaign/mission content.
- **Why:** Model source carries cost, quality, licence and look consequences; choosing it silently produced content whose model origin the user had not agreed to and rework afterwards.
- **Verify:** Design brief has `MODEL_SOURCE:` with the allowed sources; delivery report names the source used per custom entity; manual.
- **Enforcement:** manual

### GEN-HONEST-PROOF-LEVEL: Say which proof level was reached

- **Rule:** Static checks and simulations are not in-game proof. Report for every claim whether it was checked statically, in a simulation, on a test map the user ran, or not at all. Never report "green" for paper-only checks.
- **Why:** Maps reported as verified failed on the first load because they had never been opened in the game or editor.
- **Verify:** Self-review "not tested in game" answer; review-claims check (BW).
- **Enforcement:** partial - checks: `self_review`

### GEN-PORT-ONLY-EXISTING-MECHANICS: Rules stay in their game

- **Rule:** Feedback stays in the game it was given for. Never port Warcraft III rules to StarCraft or the other way round unless the user says a rule is general. When an idea moves to another game, first verify the mechanic exists there (Brood War has no items, hero XP or day/night); if it does not, mark it "no" instead of inventing a substitute. The absence of a mechanic is not a rule.
- **Why:** WC3-derived rules leaked into StarCraft guides and checks and had to be removed.
- **Verify:** Manual: each rule doc names its game.
- **Enforcement:** manual

### GEN-EXAMPLES-ARE-STRUCTURE: Examples show structure only

- **Rule:** Repository examples show the pipeline and file structure only. Never copy an example's mission design, layout, story, exception lines or numbers. Design lists and catalogues are prompts, not boundaries; invent your own.
- **Why:** Agents delivered thin variants of the example mission and copied its exception lines.
- **Verify:** The gate refuses unchanged examples and copied exception lines.
- **Enforcement:** automated - checks: `not_example`

### GEN-ENGLISH-DELIVERABLES: Everything public and in game is English

- **Rule:** All in-game text, names, dialogue, documents, catalogues and file names that end up in a map or a public repository are English. Chat with the user stays in the user's language.
- **Why:** Design notes and quest text were delivered in German.
- **Verify:** Manual; the design note template is English.
- **Enforcement:** manual

### GEN-DESCRIPTIVE-FILE-NAMES: Deliveries have descriptive names

- **Rule:** Files sent to the user carry campaign, chapter and mission title (e.g. Campaign_Ch2_Mission_Title.w3x and _Minimap.png), never bare M1/M2. Send only the maps made or changed in the current session, as one ZIP.
- **Why:** The user received a folder of M1..M8 files and could not tell versions apart.
- **Verify:** Gate names the delivery ZIP; manual.
- **Enforcement:** manual

### GEN-TOP-DOWN-PREVIEW: Preview is a top-down image from the real map data

- **Rule:** Every finished map comes with a PNG preview rendered top-down (minimap style) from the real map data, no oblique reconstructions, and the minimap image is embedded in the map. "Make the map look better" means the map file, not the PNG.
- **Why:** Oblique reconstructed previews hid the real terrain problems.
- **Verify:** Preview checks.
- **Enforcement:** automated - checks: `deliver_gate`
