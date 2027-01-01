# SC2 story delivery: how Blizzard's campaign missions tell their story in the mission

Derived findings only. Source: the `MapScript.galaxy` files of the Blizzard campaign missions in the local SC2 game data
(Wings of Liberty `t*` missions, Heart of the Swarm `z*` missions, a few others; 53 scripts read, 49 regular missions
after removing tutorials, the arcade map and story-mode hub maps) plus the campaign trigger libraries
(`CampaignLib`, `SwarmCampaignLib`, `VoidCampaignMissionLib`) and `NativeLib`. No script text is copied here; trigger
and function names are quoted as names only. Measured with a static script scan (counts of calls and trigger names),
not in game. Owner feedback that triggered this study: The Molt (2026-12-09) told its story like StarCraft 1 (a run
of voice lines with text at the start, no cinematic).

## Numbers (49 regular missions)
| What | Result |
|---|---|
| Missions with an intro sequence (trigger names `Intro*`, `Briefing*`, `Opening*` with cinematic/sequence actions) | 49 of 49 |
| Missions with a victory/outro sequence (`Victory*Cinematic`, `VictoryAction`, `Outro*`) | 47 of 49 |
| Missions with mid-mission cinematics (`Mid*Cinematic`, scripted beats) | 31 of 53 scripts |
| In-mission dialogue triggers that enter the trigger queue (`...Q` triggers with `TriggerQueueEnter` and transmissions, outside cinematics) | every mission; median 19 per mission |
| Transmissions sent per mission (all, incl. cinematics) | median 46 (31 outside cinematics) |
| Transmission calls with the portrait explicitly hidden (`DontShowPortrait`) | 9 of 53 scripts, only inside cinematics where the speaker is on screen |
| Extra wait between two consecutive transmissions in one trigger | median 0 s, 89 % at most 1 s, p90 2 s (the next line follows when the previous one ends) |
| Skippable cinematics (`TriggerSkippableBegin`) | 52 of 53 scripts |
| AI time paused during cinematics (`AITimePause(true)` or `GlobalCinematicSetting`) | 38 scripts directly, all through `libNtve_gf_GlobalCinematicSetting` |
| All units paused during cinematics (`UnitPauseAll(true)`) | 48 scripts; cinematic actors are unpaused one by one (`libNtve_gf_PauseUnit`) |
| Camera shots per mission (`CameraApplyInfo`) | median 17 |
| Actor animations played in scripts (`libNtve_gf_PlayAnimation`) | 49 scripts, median 7 |
| Fades (`CinematicFade`) | 53 scripts, median 13 |
| Mission timers paused in cinematics (`TimerPause(..., true)`) | 29 scripts; `GameSetMissionTimePaused` through `GlobalCinematicSetting` in all |

## The intro cinematic pattern (WoL "Briefing" sequences and HotS "Intro" sequences)
1. A queue trigger (`IntroQ`/`BriefingQ`) runs Setup, Cinematic, CinematicEnd and Cleanup one after another
   (`TriggerExecute(..., true, true)` each), inside `TriggerQueueEnter`/`TriggerQueueExit`.
2. **Setup**: instant fade to black, cinematic mode on (`libNtve_gf_CinematicMode`: letterbox bars, UI hidden, cursor
   hidden, input off, sound channels in cinematic mode), the global cinematic setting on (`libNtve_gf_GlobalCinematicSetting`:
   game speed fixed, AI time paused, mission time paused, charges/cooldowns paused, fog and black mask off), time of day
   paused, XP gain off, all units paused, temporary cinematic units created and hidden.
3. **Cinematic** (the only skippable part, `TriggerSkippableBegin(PlayerGroupAll(), 0, null, true, false)`): fade in,
   a series of camera shots (`CameraApplyInfo` with placed camera objects, blend times of 0-11 s, often timed to the
   length of the voice line), scripted unit moves and attacks, actor animations (`PlayAnimation`, actor messages),
   sound effects and music cues, and voiced transmissions. Inside a cinematic the speaker is usually on screen: the
   transmission shows the portrait at the bottom left (`CinematicPortrait` BottomLeft) or no portrait at all.
   Each shot waits for its line (`TransmissionWait(TransmissionLastSent(), 0.0)`).
4. **CinematicEnd**: hide all cinematic portraits; if the player skipped, a short fade.
5. **Cleanup** (runs whether or not the player skipped): stop leftover sounds and transmissions (`TransmissionClearAll`),
   remove temporary units, put every story unit where the cinematic would have left it (the skip must give the same
   end state), unpause units, restore damage/invulnerability changes, clear messages, camera back to the default view
   over the player's start (`CameraApplyInfo(CameraInfoDefault)` + pan), cinematic mode off, global setting off,
   fade in, then start the game (`StartGameQ`: objectives, AI, timers).
- Mid-mission cinematics use the same frame plus `CameraSave`/`CameraRestore` and store/restore the unit selection.
- Victory: a short victory cinematic (camera on the objective, last lines, explosion or departure), then the victory
  screen. 47 of 49 missions end with one.

## In-mission dialogue (transmissions)
- All in-mission speech goes through one library function (`SendTransmissionCampaign` in each campaign library). It
  shows a large talking-head portrait at the left of the screen (`CinematicPortrait` CenterLeft during play,
  BottomLeft during cinematics), plays a short transmission cue sound when a new portrait opens, flashes the speaking
  unit (`TransmissionSourceFromUnit(unit, flash, ...)`) and keeps the subtitle and speaker name from the conversation
  data. A "keep portrait visible" option chains lines of one exchange without the portrait closing in between.
- Dialogue is event-driven: about 20 small queued triggers per mission react to the player (first contact, an
  objective done, a hero hurt, a timer at one minute, a new unit type unlocked, an ally under attack). Each enters the
  trigger queue, so two exchanges never overlap; lines within one exchange follow each other directly.
- The game is NOT paused for transmissions. Only cinematics pause the AI, the timers and the units.
- Text-only messages are used for objectives, hints and timers, never for character speech. Voice without portrait
  happens only in cinematics where the speaker is visible.

## What BW-style delivery looks like (the mistake)
- A wall of voice lines at mission start with the camera fixed or panning once, objectives shown at the same time,
  no letterbox, no shots, nothing moving: that is a Brood War briefing moved into the game.
- No intro cinematic, no outro, and few reactions during play.

## Rules derived (MIS-SD-01..04, check `story_delivery`)
1. Every SC2 campaign mission opens with an in-engine intro cinematic: letterbox and input off, at least two camera
   shots, at least 4 scripted actions showing the threat acting (units move or attack, animations play; MIS-STORY-03), voiced lines, skippable, and a
   cleanup that gives the same end state when skipped and gives the player back input, UI and camera.
2. In-mission dialogue uses portrait transmissions (talking heads) through the queue; lines follow each other with at
   most about 1 s between them; no overlap; no text-only or sound-only character speech.
3. Dialogue reacts to play: several in-mission exchanges besides the opening (Blizzard median 19 queued dialogue
   triggers); the opening outside the cinematic stays short (objectives plus at most a few lines).
4. Every mission ends with an outro cinematic or a cinematic victory beat before the victory screen.
5. AI, mission timers and countdowns pause during cinematics; nothing pauses for ordinary transmissions.

Proof level: static script analysis of Blizzard maps; the forge's own helpers are checked statically (Galaxy
checker), the look in game must be confirmed by the owner.
