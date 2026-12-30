# SC2 stealth and infiltration missions (library notes, 2026-12-09)

What the forge provides for missions where the player sneaks rather than fights (Hollin Reach, The Long Molt ch3).
Static proof only: plaxtony type-checks the runtime; how it feels needs a play test.

## Alarm network (`MapProject.alarm_net`, runtime `sc2forge/stealth.py`, rules MIS-ALARM-01/02, check `stealth_rules`)
- **Sensors** (structures, e.g. a Sensor Tower clone "Watchlight"): raise the alarm when a target-player unit stays
  inside the radius for the trip delay (a galaxy expression, so it can depend on the difficulty).
- **Watchers** (units, e.g. a Marauder clone "Watchman"): start calling when they see a target unit; a "Calling... n"
  label counts down over their head; the alarm is raised at 0 unless the watcher dies or is lured first. A watcher that
  lost sight keeps calling (it already saw you).
- **Seen** = the owner has vision of the spot (`VisIsVisibleForPlayer`, so cliffs and cave walls block it) and, for a
  burrowed or cloaked unit, a registered detector (Missile Turret, Raven, ...) of the owner stands within its radius.
- **Consequence** is mission code in the `on_alarm` handler: it must update a live counter and announce the alarm
  (line or ping); the runtime pings the alarm point itself. The alert never decays silently.
- **Visible circle:** a Sensor Tower clone inherits `SensorTowerRadar` (Radar 30 in Liberty, 22 in Void Multi) and the
  stock `CActorRange SensorTowerRadar` that draws that ring. Drop it (`custom_unit(remove_behaviors=['SensorTowerRadar'])`)
  and add `custom.range_ring(bid, radius, name, tooltip, public=True)`: a hidden buff and a `CActorRange` with the real
  radius, created on `Behavior.<bid>.On`, visible to all players in the game world but not on the minimap. Document
  `RANGE_INDICATOR_PUBLIC` for that ring in `Design_Note.md` (GEN-RANGE-01).

## Lure (`MapProject.lure`) and patrols (`MapProject.patrol`)
- A point-target ability (`custom.custom_target_ability`, a `CAbilEffectTarget` with Range and a CursorEffect that shows
  the radius) fires the trigger on `c_abilEffectStageCast`; `EventUnitTargetPoint()` gives the point. Sensors within the
  blind radius stop seeing for the blind time; ground units of the lure player within the pull radius walk to the point
  and their calls pause. Unknown until tested: whether stock unit AI overrides the move order when an enemy is in range.
- Patrols loop over 2-4 waypoints with attack-move and are re-issued when the unit is idle after a lure or a fight.

## No-pathing walls (`MapProject.wall_off_unreachable`)
Cave and ice walls built as walkable-level mass that no ramp reaches are painted `CellAttribute_Pnp` (255 per cell).
The checks treat painted cells as walls, so solid rocks on them are not walk-through (GEN-DOOD-03) and they are not
reported as unreachable pockets (GEN-TER-12).

## No-base missions (`NO_BASE:` brief line, rule MIS-NOBASE-01)
`base_layout` accepts a mission without resource bases only with `NO_BASE: <reason of 8+ words>`, no player town hall and
no player worker. Resource clusters that exist are still laid out strictly.

## Supply without supply structures
Blizzard campaign scripts set `c_playerPropSuppliesMade` (e.g. 200 for the user) and cap with
`c_playerPropSuppliesLimit`; the forge sets both for a squad mission so the bar reads the intended cap.

## Cinematic scene steps
`('temp', ...)` creates a scene unit removed at the end; `('kill', unit)` plays its death on screen (also applied after
a skip); `('remove', unit)` takes it off early; `('anim', unit, 'Birth')` plays an animation.
