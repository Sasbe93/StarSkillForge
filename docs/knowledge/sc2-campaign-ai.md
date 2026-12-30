# Blizzard campaign enemy AI: what the scripts do (names only)

Static scan of 60 campaign `MapScript.galaxy` files (53 missions) plus the campaign trigger libraries; function names
only, no script text. Owner request (2026-12-09): every computer player needs a deliberate AI decision.

| Function (name only) | Scripts |
|---|---|
| `AICampaignStart` (campaign AI) | 32 |
| `AIAttackWaveSend` | 38 (with `AIAttackWaveAddUnits4` in 22, `AIAttackWaveSetGatherPoint` in 29) |
| `AIToggleBulliesInRegion` | 25 |
| `AISetUnitScriptControlled` | 38 |
| `AINearestTownBullyRebuild` (rebuild) | 13 |
| `libNtve_gf_DeclareNextTown` (expansion declared) | 4 |
| `AISetDifficulty` | 5 |
| `AIInitCampaignHarvest` | 3 |
| `MeleeInitAI` / `MeleeAIStart` (ladder-style AI) | 0 |
Reading: Blizzard campaigns drive enemies with the campaign AI and scripted attack waves; rebuilding destroyed
structures is common, expanding is rare (4 of 60), and the melee AI is never used. Our forge uses `MeleeInitAI` for
computer slots (which builds and expands on its own) and `MapProject.scripted()` for no-AI players.

## Decision per player (`AI_PLAN`, `MIS-AI-03`, check `ai_plan`)
`AI_PLAN: P<n> :: expand | rebuild | static | static_waves :: reason (25+ characters)`.
- expand: melee AI computer slot and a free expansion nearer to it than to the player;
- rebuild: computer slot with AI;
- static / static_waves: scripted player (no melee AI); static_waves also needs scripted waves or drops from that player.

## Custom scripted AI

For a custom AI that manages its own economy and armies, see `docs/rules/ai.md` (`GEN-AI-01` to `GEN-AI-25`).
