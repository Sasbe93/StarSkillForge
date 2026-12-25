# Custom model size budget (StarCraft II)

Rule ids: `GEN-MODELSIZE-01`..`04` (`docs/rules/general.md`). Check: `tools/sc2model/check_size_budget.py`.
Applies whenever a map or mod gets custom or imported models, textures, portraits, sounds or other imported assets.

> The limits below were researched on 2026-12-25 from public sources. Blizzard publishes no current per-document limit,
> and community reports describe server-side bugs that changed over time. Treat the numbers as planning guidance,
> re-check the sources when limits matter for a project, and never present a static size check as proof that publishing works.

## 1. Platform limits

| Limit | Value | Source and status |
|---|---|---|
| Published files per Battle.net account | up to 80 maps or mods ("slots") | Editor guide "Publishing" (s2editor-guides.readthedocs.io/Classic_Tutorials/04_Misc/publishing/), read 2026-12-25 |
| Total published size per account | no more than 300 MB | same guide; a community post (Reddit r/starcraft2, about 2023) says about 315 MB |
| Per map / per mod (historic) | 20 MB per map (raised from 10 MB), 100 MB total per account at that time | Blizzard News "Custom Map Storage Limits Increased", December 2010 |
| Per document today | no official figure found | The publishing guide lists only the account limits |
| Per document, community report | US and KR regions were capped at about 30-100 MB per document by a server-side bug (`GATEWAY_FILE_APPEND_ERROR`); reported as fixed "recently" without an official statement, and it could return | Blizzard SC2 forum thread "Want increased upload limits for arcade?", 13-14 March 2026 |
| Large mods | publishing a mod of about 196 MB of compressed data failed while parts of about 123 MB worked | Reddit r/starcraft2, about 2023 (community report) |
| Upload speed | publishing uploads are throttled, about 1 Mbit/s or less depending on region | same forum thread, March 2026 (community report) |

Practical consequence: a single published document above about 30 MB is in a range where publishing problems were
reported, and every published map, mod and dependency counts toward the 80 slots and the ~300 MB per account.

## 2. Dependencies and asset mods

- A map can use published mods as dependencies. Large asset sets (models, textures, sounds) can live in one or more
  asset mods, so the map itself stays small. Each dependency is its own published document and counts toward the
  account limits, and players download the dependencies together with the map.
- A community "chain of mods" trick pins dependencies to fixed revisions and then overwrites the content mods with
  empty archives to free account space (forum thread above, March 2026). It is tiresome to maintain, removing or
  unlinking a document in the chain may break lobby creation (unverified), and it relies on undocumented behaviour.
  Mention it only as a last resort for very large projects, never as the default.
- Dependencies must be published by the same account or be unlocked public mods; a locked mod of another author cannot be used.

## 3. Download and load time for players

- Every player who does not already have the current revision downloads the map and its dependencies in the lobby
  before the game can start. Larger files mean longer waits, and slow or throttled transfers make big maps unpopular.
- Recommendation: keep a map meant for online play, together with its dependencies, around 20-30 MB when possible,
  and tell the user the expected download size.

## 4. Typical sizes of custom models

Measured examples (one custom unit model with its textures; compressed = deflate level 9, close to what an archive stores):

| Asset | Uncompressed | Compressed |
|---|---|---|
| Custom unit model, `.m3` about 2.8 MB, with 1024 px diffuse/normal and smaller extra textures | about 7.0 MB | about 4.7 MB |
| Custom unit model, `.m3` about 2.5 MB, with 2048 px diffuse, normal and specular textures | about 16.5 MB | about 9.3 MB |
| Detailed portrait model with many textures (2048 px diffuse/normal) | about 25 MB | about 15 MB (up to about 19 MB depending on packaging) |

Textures are often the largest part, and normal maps compress worst. Already compressed DDS data shrinks little in the archive.

Rough capacity: with about 5 MB per unit model, a 30 MB document holds roughly 4-6 such models once terrain, sounds
and other content are counted; with 2048 px textures or a portrait per unit, only 1-3.

## 5. Budget tips

- Texture resolution: use the lowest resolution that still looks right at game camera distance (512 or 1024 px for most units); 2048 px only where close-ups need it (portraits).
- Compression: DXT1 for opaque textures without alpha, DXT5 where alpha is needed (team-colour mask), BC3N/DXT5N for normal maps; never ship uncompressed textures.
- Share textures between models (variants, team versions, portraits derived from the unit) instead of duplicating them.
- Keep geometry and animation data lean: fewer bones, fewer and shorter sequences, remove unused sequences and unused files.
- Portraits: a custom portrait can cost more than the unit model. Use a stock portrait or a still image where a custom portrait adds little.
- Move large asset sets into a published asset mod that several maps share.
- Audio: `.ogg` instead of `.wav`, mono where stereo is not needed.

## 6. Rule for the agent

1. **Before** the first custom or imported model is added to a map or mod, tell the user:
   the platform limits (section 1), the estimated size per model including textures and portrait (measure the real
   files when they exist, otherwise use section 4), how many such models fit in the planned budget, and the budget tips.
   Let the user decide the budget or the trade-offs before building many models.
2. Record the budget in the design brief or design note: `SIZE_BUDGET: <MB> :: <reason>` (default warning threshold 30 MB per published document).
3. Track the running size: run `python3 tools/sc2model/check_size_budget.py <map or mod> [--budget-mb N]` after adding
   models and before delivery. It lists the archive size, the largest imported files and warns above the budget.
4. Warn the user as soon as the running size passes the warning threshold or the planned number of models no longer fits,
   and propose savings (section 5) instead of silently exceeding the budget.
5. Report the final size of every delivered map, mod and dependency in the delivery notes. Static size checks do not prove publishing or downloading works.
