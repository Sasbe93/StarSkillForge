# SC2 editor / Galaxy notes — the mission

Research notes only (2027-01-01). No map or code was edited for this file.
the built map components is git-ignored in this repo (`.gitignore:2`), so this file is local /
not committed. Signatures below are cross-checked against the repo's local
trigger-library copies (`external/TriggerLibs/natives.galaxy`,
`external/TriggerLibs/NativeLib.galaxy`, `external/TriggerLibs/GameData/Sound.galaxy`)
and the Galaxy API reference at mapster.talv.space, which also shows Blizzard
campaign usage examples. Where a community source disagrees with the natives,
the natives win (see "Unreliable source" at the end).

Current implementation referenced: `the mission_components/MapScript.galaxy`
(and the TestRun twin) — `vsf_SayFrom` ~L144, `vsf_HidePortraits` ~L131,
`vsf_CineBegin/End/Restore` ~L285–341, cinematic bodies ~L691–745,
victory ~L794–801; TestRun spoiler code ~L751–805.

## 1. Transmission + portrait hide

Key APIs:

```galaxy
// natives.galaxy:3640 — marked deprecated/hidden in current API docs;
// TransmissionSendForPlayerSelect(..., bool isSelect) is the newer native
// (listed in external/TriggerLibs/natives_missing.galaxy:44, i.e. NOT in the
// local natives copy — do not switch blindly, verify availability first).
native int TransmissionSendForPlayer(playergroup players, transmissionsource source,
    int targetPortrait, string actorLink, string targetAnim, soundlink soundLink,
    text speaker, text subtitle, fixed duration, int durationType,
    bool waitUntilDone, int owningPlayer);
native int  TransmissionLastSent();
native void TransmissionClear(int t);
native void TransmissionClearAll();          // stops voice+subtitle now;
                                             // triggers waiting on it resume
native void TransmissionClearGroup(playergroup players);
native void TransmissionWait(int t, fixed offset);
native bool TransmissionIsComplete(int t);
native bool TransmissionPlayerHasActiveTransmission(int inPlayerId);
// durationType: c_transmissionDurationDefault/Add/Sub/Set (0/1/2/3)
// c_transmissionTransitionDuration = 0.5 (portrait slide in/out)

native void PortraitSetVisible(int p, playergroup players, bool isVisible, bool forceVisible);
native bool PortraitVisible(int p, int player);
native void PortraitForceTransition(int p, bool isVisible, bool isInstant);
native void PortraitSetOffscreen(int p, bool isOffscreen);
native int  PortraitGetGame();               // the console unit portrait
int libNtve_gf_CinematicPortrait(int position);   // positions 0..5, creates on first call
void libNtve_gf_HideAllCinematicPortraits(playergroup players);
int libNtve_gf_FullscreenPortrait();              // index 6, NOT covered by HideAll
```

Facts / pitfalls:

- `libNtve_gf_HideAllCinematicPortraits` hides exactly the six cinematic
  positions (TopLeft/TopRight/BottomLeft/BottomRight/CenterLeft/CenterRight).
  It does **not** hide the fullscreen portrait or the game (console) portrait.
  Blizzard code that uses those hides them explicitly, e.g.
  `PortraitSetVisible(libNtve_gf_FullscreenPortrait(), PlayerGroupAll(), false, false)`.
  the mission only ever targets BottomLeft (cinematic) / CenterLeft
  (in-mission), so HideAll covers its portraits in principle.
- Blizzard's canonical cleanup sequence (campaign examples) is:
  `TransmissionClearAll(); libNtve_gf_HideAllCinematicPortraits(PlayerGroupAll());`
  sometimes plus `SoundStopAllTriggerSounds(false);` and explicit
  `PortraitSetVisible(libNtve_gf_CinematicPortrait(...CenterLeft/BottomLeft), ..., false, false)`.
  The current `vsf_HidePortraits` + `TransmissionClearAll` already matches this.
- `libNtve_gf_CinematicMode(false, ...)` itself calls
  `TransmissionClearGroup` (Mission transition style) and
  `libNtve_gf_HideAllCinematicPortraits` before restoring UI. So a portrait
  still standing after restore was either re-shown after that point, never
  actually hidden (transition still animating — portraits are created with
  `PortraitUseTransition(..., true)`, transition duration 0.5 s), or is not
  one of the six cinematic portraits.
- Hypotheses to test if the left portrait still stands (not proven):
  1. A queued `vsf_SayFrom` thread re-shows CenterLeft after cleanup
     (non-cinematic lines wait while `vsf_inCinematic`, then fire on restore;
     `vsf_CineEnd` also force-resets `vsf_talking` while a cinematic line
     thread may still be in its real-time wait).
  2. Hide started the 0.5 s slide-out transition and the screenshot/assert
     happened during it; `PortraitVisible` may already read false while the
     frame is still on screen. Candidate hardeners:
     `PortraitForceTransition(p, false, true)` and/or
     `PortraitSetOffscreen(p, true)` after `PortraitSetVisible(..., false, false)`.
  3. The visible frame is the game portrait, not a cinematic portrait —
     then only `PortraitSetVisible(PortraitGetGame(), ...)` / UI restore
     affects it, and HideAll will never clear it.
- `vsf_HidePortraits` loops `libNtve_gf_CinematicPortrait(pos)` for pos 0..5,
  which **creates** any not-yet-existing portrait as a side effect. Harmless,
  but the TestRun portrait assert also creates the portraits it checks, and it
  only asserts BottomLeft/CenterLeft visibility flags — not fullscreen/game
  portrait, and not "frame actually gone after transition".
- Manual bounded wait (current: `Wait(duration + 0.5, c_timeReal)`) vs
  `waitUntilDone=true` / `TransmissionWait`: `TransmissionClearAll` resumes
  triggers waiting on a transmission, so a wait-based line ends cleanly on
  skip/clear. A pure timed wait does not react to clear and must be bounded
  by real time (see §2).

## 2. Cinematic auto-end / skip

Key APIs:

```galaxy
native void TriggerSkippableBegin(playergroup allowedToSkip, int requiredCount,
    trigger onSkip, bool testConds, bool waitUntilDone);  // Esc skips
native void TriggerSkippableEnd();
native void TriggerAddEventTriggerSkipped(trigger t, int inPlayer, trigger inTrigger);
void libNtve_gf_CinematicMode(bool onOff, playergroup players, fixed duration);
void libNtve_gf_GlobalCinematicSetting(bool onOff);
native void CinematicMode(playergroup players, bool cinematicMode, fixed duration);
native void CinematicFade(bool fadeIn, fixed duration, int style,
    color inColor, fixed transparency, bool waitUntilDone);
native void Wait(fixed duration, int timeType);  // c_timeGame / c_timeReal
```

Facts / pitfalls:

- "Allow Trigger to be Skipped" (`TriggerSkippableBegin`, requiredCount 0 =
  one player pressing Esc) makes the **current trigger thread** skippable;
  it must be called inside the trigger that runs the cinematic body, which
  the current code does (`vsf_Cine_intro/outro`). Editor tutorial wording:
  player can "skip the remaining Actions of the Trigger by hitting [Esc]".
  Cleanup therefore has to live outside/after the skippable body (current
  Begin → body trigger → End/Restore structure is the right shape), or in
  the `onSkip` trigger parameter (currently `null`).
- The current code never calls `TriggerSkippableEnd()`. Whether it is
  required to close the skippable section is **not documented** in the API
  reference found; only an unreliable community skill claims it "must match
  every Begin". If added, placement matters: put it after the
  `vsf_cineCompleted = true;` line, never before it, so a skip that jumps to
  the End cannot mark the cinematic completed. Verify in game either way.
- Auto-end depends on every wait in the body actually expiring.
  `libNtve_gf_GlobalCinematicSetting(true)` pauses AI time, mission time,
  charges/cooldowns, locks game speed to Normal and disables fog/mask;
  `UnitPauseAll(true)` pauses units. Waits on `c_timeGame` and
  `TransmissionWait` can stall while the world is paused — the current code
  already uses `Wait(..., c_timeReal)` in the body and in `vsf_SayFrom`,
  which is the correct pattern for cinematic timing. Any future
  `c_timeGame` wait inside a cinematic body is a hang suspect
  (note `vsf_CineBegin` waits `c_timeGame` for a talking non-cinematic line
  *before* entering cinematic mode — that one is outside the pause).
- `libNtve_gf_CinematicMode(true)` also: hides game UI, letterboxes
  (`UISetMode c_uiModeLetterboxed`), clears all messages
  (`UIClearMessages c_messageAreaAll`), hides cursor, pauses
  charges/cooldowns, and resets sound channel volumes to the Cinematic
  preset (Dialogue 100, Voice 0, Alert 0, Music 70 — see §5).
  `CinematicMode(false)` reverses this and, per §1, clears transmissions
  and hides cinematic portraits. Toggling it is therefore not a no-op for
  spoiler/mute state (§4/§5): reapply mute/black after every toggle.
- `CinematicFade`: `fadeIn=true` fades **in from** the color (reveals),
  `fadeIn=false` fades **out to** the color (black with
  `ColorWithAlpha(0,0,0,0)`, transparency 0.0). Current usage matches
  Blizzard campaign examples exactly. `waitUntilDone=true` blocks the
  thread for the fade duration.

## 3. GameOver / victory trigger

Key APIs:

```galaxy
const int c_gameOverVictory = 0;
const int c_gameOverDefeat  = 1;
const int c_gameOverTie     = 2;
native void GameOver(int player, int type, bool showDialog, bool showScore);
// showScore is obsolete since 2.0 (no effect); showDialog controls the
// victory/defeat dialog. Blizzard campaign code typically uses
// GameOver(1, c_gameOverVictory, false, false) after its own transition.
native void GameSetNextMap(string inMap);  // single-player offline only
```

Facts / pitfalls:

- `GameOver` is per-player and immediate; there is no separate "victory
  trigger" native — the mission trigger decides, then calls `GameOver`.
  Current code: poll recount → objective completed → outro cinematic →
  `GameOver(1, c_gameOverVictory, true, true)`. That ordering (cinematic
  before GameOver, run with wait) matches the editor tutorial pattern
  ("Run Trigger … Wait until it finishes. Otherwise the game will end
  before the cutscene is done").
- Guard against double-fire and empty-set victory in mission logic, not in
  `GameOver` (current `vsf_won` / `vsf_objArmed` guards do this). A poll
  loop (`Wait(1.0, c_timeGame)`) only advances while game time runs — it
  will not recount during a cinematic/global pause, which is fine as long
  as victory is not expected to trigger mid-cinematic.
- In the TestRun, `GameOver` is called by the MainRun summary after its own
  assertions; the mission's own victory path (outro + GameOver from
  `vsf_RecountColonies`) can race it once the third colony dies. Whichever
  fires first ends the game — assertions after that point may never log.
  Sequence the TestRun so its summary/log write happens before, or
  suppress the mission GameOver in the TestRun build; do not rely on both.

## 4. Spoiler black (TestRun)

Key APIs:

```galaxy
native void CinematicFade(bool fadeIn, fixed duration, int style,
    color inColor, fixed transparency, bool waitUntilDone);
native void UISetWorldVisible(playergroup players, bool isVisible); // 3D world only
native void UIClearMessages(playergroup players, int messageArea);
    // c_messageAreaAll/Chat/Objective/Directive/Error/Subtitle/Cinematic/Debug/Warning/Cheat
native void UIHideCinematicText(playergroup players);
native void UISetFrameVisible(playergroup players, int frameType, bool visible);
    // e.g. c_syncFrameTypeObjectivePanel, ...MinimapPanel, ...AlertPanel
void libNtve_gf_HideGameUI(bool showHide, playergroup players);
```

Facts / pitfalls:

- **`CinematicFade` only fades the game world.** The API docs for the
  separate `CutsceneFade` state this explicitly: "This is separate from
  Cinematic Fade, which only fades the game world." Portraits, subtitles,
  dialogs, objective panel, counter panels and other UI stay fully visible
  on top of the black fade. Same for `UISetWorldVisible(false)` (3D world
  only). So the current TestRun black loop
  (`CinematicFade(false, 0.0, ...)` every 0.5 s) can never by itself deliver
  "spoilers off = no character videos, no voices, no plot/mission text".
- Complete spoiler-off therefore needs suppression at the source, not just
  black:
  - Portrait/video: do not show it — gate the transmission itself
    (skip `PortraitSetVisible(true)` and the send, or send with
    `c_invalidPortraitId`, no speaker/subtitle). Hiding after the fact
    races the 0.5 s transition.
  - Voice: mute the Dialogue channel (§5) and/or don't send the sound.
  - Plot text: don't send subtitle/speaker; `UIClearMessages(...,
    c_messageAreaSubtitle)` / `c_messageAreaCinematic` only clears
    already-shown message areas and may not clear a live transmission
    subtitle — `TransmissionClearAll()` does.
  - Mission UI: objective panel (`UISetFrameVisible(...,
    c_syncFrameTypeObjectivePanel, false)`), counter dialog
    (`DialogSetVisible(..., false)`), minimap/alert panels as needed.
    The MainRun stage/status dialog is intentional and stays.
  - Timing trade-off: if suppressed lines return immediately, cinematic
    duration collapses (fluid, but no longer proves auto-end timing);
    if they keep their real-time wait silently, timing is proven but the
    run is slower. Decide explicitly; don't get either by accident.
- Reapply after every cinematic toggle: `vsf_CineRestore` ends with
  `CinematicFade(true, 1.0, ...)` (fade in / reveal) and
  `libNtve_gf_CinematicMode(false)` restores UI — both fight the spoiler
  black, which is why the 0.5 s reapply loop exists. A cleaner hook is to
  reapply spoiler state at the end of CineBegin/CineRestore and on each
  `-spoiler` toggle, keeping the loop only as a safety net.
- Revealing with `-spoiler` also calls `VisRevealArea` (full map reveal) —
  that is a gameplay/vision change, not just a display toggle; turning
  spoilers back off does not un-reveal explored terrain.

## 5. Sound / voice mute

Key APIs:

```galaxy
native void SoundChannelMute(playergroup players, int channel, bool mute);
native void SoundChannelSetVolume(playergroup players, int channel,
    fixed volume, fixed duration);          // volume in percent, 0..100
native void SoundChannelStop(playergroup players, int channel);
native void SoundChannelPause(playergroup players, int channel, bool pause);
native void SoundStop(sound s, bool fade);
native void SoundStopAllTriggerSounds(bool fade);
native void SoundStopAllModelSounds();
// categories (external/TriggerLibs/GameData/Sound.galaxy):
// c_soundCategoryDialogue = 4   ("Dialogue" — transmission/voice lines)
// c_soundCategoryVoice    = 17  ("Voice" — unit acknowledgements)
// c_soundCategoryMusic = 6, Alert = 10, Message = 18, UI = 19, Movie = 2, TV = 3
```

Facts / pitfalls:

- the mission's voice files `forge voice lines` are `Category="Dialogue"`
  in `Base.SC2Data/GameData/SoundData.xml`, so
  `SoundChannelMute(PlayerGroupAll(), c_soundCategoryDialogue, true)`
  mutes the mission voice lines. Unit voices are the separate
  `c_soundCategoryVoice` channel; Blizzard campaign mute helpers mute
  Dialogue and/or Voice depending on context (examples of both exist).
  For spoiler-off, mute at least Dialogue + Voice; consider Alert/Message
  if their text/sound counts as plot.
- Prefer `SoundChannelMute` over `SoundChannelSetVolume(..., 0.0, ...)`:
  `libNtve_gf_CinematicMode` on/off calls
  `libNtve_gf_SetAllSoundChannelVolumes` which **resets channel volumes**
  (Cinematic: Dialogue 100 / Voice 0; Game: Dialogue 100 / Voice 100).
  A volume-0 mute is silently undone by the next cinematic toggle.
  Whether the mute flag itself survives volume resets is not documented —
  reapply `SoundChannelMute` after every CinematicMode toggle and on
  spoiler toggle, and unmute explicitly when `-spoiler` reveals / at run end so the
  player's normal game is not left muted.
- Muting does not stop an already-playing line's subtitle/portrait;
  combine with `TransmissionClearAll()` (and
  `SoundStopAllTriggerSounds(false)` for trigger-played sounds, as in
  Blizzard cleanup code) when switching to spoiler-off mid-line.
- `PortraitSetMuted(int p, bool isMuted)` exists for portrait-local audio;
  it is not a substitute for channel mute of transmission dialogue.

## Unreliable source warning

The LobeHub "galaxy-*" skills that rank high in search contain wrong
signatures (e.g. `CinematicFade(..., PlayerGroupAll())` with a playergroup
parameter, `SoundChannelMute(c_soundChannelMusic, true, false)`,
`c_soundChannelSpeech` constants that do not exist). Do not copy API calls
from them; use `external/TriggerLibs/natives.galaxy` + mapster.talv.space.

## Sources

- Galaxy API reference (signatures + Blizzard campaign examples):
  - https://mapster.talv.space/galaxy/reference/portrait-set-visible
  - https://mapster.talv.space/galaxy/reference/lib-ntve-gf-hide-all-cinematic-portraits
  - https://mapster.talv.space/galaxy/reference/lib-ntve-gf-fullscreen-portrait
  - https://mapster.talv.space/galaxy/reference/transmission-clear-all
  - https://mapster.talv.space/galaxy/reference/transmission-send-for-player
  - https://mapster.talv.space/galaxy/reference/transmission-send-for-player-select
  - https://mapster.talv.space/galaxy/reference/trigger-skippable-begin
  - https://mapster.talv.space/galaxy/reference/trigger-add-event-trigger-skipped
  - https://mapster.talv.space/galaxy/reference/game-over
  - https://mapster.talv.space/galaxy/reference/preset-game-over-type
  - https://mapster.talv.space/galaxy/reference/cutscene-fade
  - https://mapster.talv.space/galaxy/reference/ui-set-world-visible
  - https://mapster.talv.space/galaxy/reference/sound-channel-mute
  - https://mapster.talv.space/galaxy/reference/sound-channel-set-volume
  - https://mapster.talv.space/galaxy/reference/sound-channel-stop
- Editor tutorial (skippable cinematic + victory cinematic ordering):
  https://s2editor-guides.readthedocs.io/Classic_Tutorials/02_Trigger_Module/4/
- Local repo copies (authoritative for what this build can call):
  `external/TriggerLibs/natives.galaxy` (Cinematics ~L879, GameOver ~L1917,
  Portrait ~L2864, Sound ~L3208, Transmission ~L3617, Trigger skipping
  ~L3721, UI/message areas ~L4755/L5005),
  `external/TriggerLibs/NativeLib.galaxy` (`libNtve_gf_CinematicMode`
  ~L1852, `libNtve_gf_GlobalCinematicSetting` ~L1980,
  `libNtve_gf_CinematicPortrait`/`HideAllCinematicPortraits` ~L3817,
  `libNtve_gf_SetAllSoundChannelVolumes` ~L4055),
  `external/TriggerLibs/GameData/Sound.galaxy` (category constants),
  the built map components
  (forge voice lines = Dialogue).
