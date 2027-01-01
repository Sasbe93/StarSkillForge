# Quality bar

A delivered StarCraft II map must meet all of this. The checks cover what they can; the rest is judged in the
self-review and by the user.

## Every map
- Opens in the SC2 Editor with all units, doodads, regions and triggers visible and editable (`docs/format/`).
- Terrain looks like a Blizzard map: several cliff levels, real ramps, textures blended by area, doodads that frame
  edges and paths, no flat floor, no open empty field. Numbers: `docs/terrain/measurements.md`.
- Every resource is inside the playable area and reachable; geysers are clear of doodads and blockers; bases use the
  standard 8 mineral fields plus 2 geysers layout unless the brief says otherwise.

## Campaign missions
- Four difficulties: Easy, Normal, Hard, Brutal, chosen in a dialog when the map is played on its own, read from the
  campaign when it is part of one. Each level changes enemy strength measurably.
- Enemy bases are run by a computer AI that gathers, builds and attacks. Scripted waves are allowed on top, each from
  a visible source.
- Every subtitle line has a real voice recording or TTS file; speakers are characters who cannot die before they
  speak, or the line is changed when they do.
- Portraits talk while their line plays: TTS lines have no facial data (.fxa), so the runtime plays the portrait's
  Talk animation for the line (MIS-VOICE-05); custom Protoss buildings never read "Unpowered" unless declared (MIS-CUSTOM-06).
- An opening that shows the situation (camera, a living base, voiced briefing), not a cut straight to the objective.
- The enemy makes contact before any objective can be completed; pressure continues until victory can fire.
- No quest is completed during a cinematic; rewards are not revealed in quest text.
- Memorable characters with traits, goals, flaws or conflict; a recurring antagonist across a campaign.

## Ladder maps
- Standard ladder structure: main on high ground with one ramp, natural with a defensible choke, more bases with
  rising risk, symmetric for fairness, rush distance in the measured band.
- Watchtowers, destructible rocks and paths placed for decisions, not decoration.

## Build facts and checker warnings

Data facts about a build are read from the exact build file and never assumed (GEN-PROOF-01). Checker warnings must be fixed or explicitly reported with a reason; none may be ignored or delivered silently (GEN-WARN-01).

## Agent capability limits are stated, never hidden

If you cannot deliver a feature at the quality this forge requires because your own environment lacks a needed capability — reference lookup or application, image/video generation, model viewing or rendering, web research, a tool, or a licence — tell the user plainly before or with the delivery: what is missing, what quality limit that imposes, what alternative you used, and that this is a limitation of you or your environment, not a defect of the forge. Never silently ship a lower-quality substitute (for example code-drawn preview or loading art instead of reference-based generated art, or invented unit/building anatomy instead of researched references) and never let the user believe the forge produced that quality. This applies to every feature: preview and loading images, icons, portraits, models, music, voice, terrain references, research and testing. Offer the route that would reach full quality (for example user-supplied references or enabling the missing tool) when one exists.
