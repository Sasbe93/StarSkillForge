---
name: sc2-custom-models
description: Use when giving a StarCraft II unit, building, doodad or effect a custom look in StarSkillForge - editor-composed models (actor attachments, attach sites, scaling, tint, model swaps, particle add-ons, death/birth animations, portrait), importing assets (.m3/.m3a/.dds, paths, size limits, licensing/credits), validating that models resolve (no empty-bounds errors), and deciding between composing and importing.
---

> **Examples are for learning, never for copying.** Do not copy layout, terrain, story, names, numbers or triggers from any example mission, note or case (good or bad). Take only the principle. Accidentally reusing a few general ideas is fine.

# StarCraft II: custom models (composed and imported) (StarSkillForge)

Content rules for units and abilities: see `sc2-new-content`. File-level work: see `sc2-editor`.

Proof level: from Blizzard GameData (read locally) and public editor guides. Not tested in the SC2 Editor or in game. Items marked **(unverified)** were not confirmed.

## 0. Two meanings of "custom model"
- **Composed in the editor**: existing Blizzard models combined through actors, attach sites, scale, tint, swaps and particle add-ons. No file import. The look is new, the geometry is stock.
- **Imported**: a new `.m3` model (with `.dds` textures and optional `.m3a` animations) shipped inside the map archive.
- Choose deliberately and record `VISUAL <id> :: composed|imported :: parts :: reason`. Imports are allowed and wanted when they raise quality (see licensing in section 4).

## 1. The visual chain
`CUnit` <- `CActorUnit unitName="<unit>"` -> `CModel` (`.m3` path) ; portrait `CModel`; death models via `DeathArray index="Normal|Blast|..." ModelLink= SoundLink=` on the unit actor.

- The actor supplies model, portrait, death art and sounds. A unit without a unit actor has no model.
- Model scale: prefer `ScaleMin`/`ScaleMax` on the `CModel`. Actor `SetScale` is for temporary changes (buffs).
- Actors are client-side only and do not change gameplay. Never use actors to track game state.
- Actor events are reversed: the actor declares when it is created/destroyed: `<On Terms="..." Send="..."/>`. Terms are joined by `;` (AND), `!` negates, `*` is a wildcard for one segment.

## 2. Composed models
### Attachment (the main tool)
- Make a `CActorModel` with parent `ModelAddition`, set `Model` to the attached model's `CModel`, set `Host Subject="::Creator"`, set `HostSiteOps Ops="SOpAttach<Site>"`.
- Link it to the unit actor from the attached actor with a creation event, e.g. `<On Terms="UnitBirth.<unit>" Send="Create <attached actor>"/>` **(exact syntax of the create/host link: community guide; check in Blizzard data)**.
- Pre-made attach site operations in Blizzard data: `SOpAttachOrigin`, `SOpAttachOriginStationary`, `SOpAttachCenter`, `SOpAttachOverhead`, `SOpAttachHardPoint`, `SOpAttachWeapon*`, and `SOpAttachHead` (named in the guides). Each carries an attachment query; the host attaches to the base's attachment point of that type. If the base model has no such point, the host may appear at the wrong place (or 0,0,0 when no query is given).
- Position, rotation and scale tweaks: `CActorSiteOpLocalOffset` (`LocalOffset value="x,y,z"`), `CActorSiteOpRotationExplicit` (Forward/Up vectors). Site operations are ORDER-SENSITIVE.
- Attachments can be chained (host on host). With careful scale and offsets a unit can look completely different (wiki hint; Blizzard's Terratron example in the guides).

### Other composition tools (messages confirmed in Blizzard data unless noted)
| Tool | Message / field | Note |
|---|---|---|
| Tint | `SetTintColor 255,170,170` (comma-separated) | blends the model's colour |
| Scale | `SetScale 1.35`, or `ScaleMin`/`ScaleMax` on the model | non-uniform scale: set all three axes |
| Opacity | `SetOpacity 0.000000 2.000000` (target, blend time) | fades |
| Model swap | `ModelSwap <CModel> <variation>` | swaps the displayed model; e.g. doodad death models |
| Variation | model variation index / `AnimGroupApply <group>` | selects an animation-group variation |
| Add-on particles | attached `CActorModel` with an effect model | fire, glow, aura, smoke; destroy after use (`ActorOrphan` -> `Destroy`) |
| Temporary | `TimerSet`, `TimerExpired` terms | timed visuals |
| Trigger-driven | Galaxy `ActorCreate`, `ActorSend` | send actor messages from triggers |

- Do not copy third-party syntax such as `SetTintColor {r g b a}` (braces): Blizzard data uses comma-separated values.

### Death, birth, portrait
- Every custom unit and building needs a visible death. Check `DeathArray index="Normal"` (and Blast/Fire etc. if fitted) on the unit actor and that the death model exists. If the model has no death sequence, add a death effect/actor (explosion, ichor burst) fitting the faction. Record `DEATH_FALLBACK <id>` when faked.
- Birth animation: `<On Terms="ActorCreation" Send="AnimPlay Birth"/>` only if the model has a Birth sequence **(sequence names are per model, unverified without a model viewer)**.
- Portrait: `PortraitModel value="..."` on the unit actor. The portrait must show the same form as the world model (form/morph consistency).
- Sounds: set `SoundArray` (Ready/What/Yes/Attack/Pissed) to a fitting stock sound set so player units respond.

### Visual size and readability
- Compare on-screen size (model extent x scale) with role and comparable stock units. Selection circle/radius and the health-bar offset must match the visible footprint.
- Projectile launch and impact points must sit at the visible weapon.
- A rock-like or wall-like model that looks impassable must be unpathable. Use a pathing blocker or a footprint that matches the visible shape.
- Vary doodads and models: do not repeat the same lava field, crater or giant rock everywhere. Use different types, sizes, groupings.

## 3. Importing assets
- Import through the editor's Importer (Module > Importer, Ctrl+I), or by writing the file into the map archive at the same path. Files must keep the path the model/data references.
- Allowed formats: models `.m3`; animation files `.m3a`; textures `.dds`; `.tga`; audio `.ogg`, `.wav`. `.png` and `.jpg` cannot be used in game (wiki).
- Paths: keep the standard layout, e.g. `Assets\Units\<Faction>\<Name>\<Name>.m3`, textures in `Assets\Textures\`. A custom texture in the wrong folder gives a flat-coloured model (community threads).
- Texture specs (SC2 Art Tools documentation): power-of-two sizes (128...2048). Diffuse DXT5 RGBA with alpha as team-colour mask; normal tangent-space BC3N/DXT5N; specular/emissive DXT1.
- Size budget (`GEN-MODELSIZE-01`..`04`, `docs/knowledge/sc2-custom-model-size-budget.md`): **before** adding custom or imported models, tell the user the Battle.net limits (up to 80 published maps or mods and about 300 MB total per account; no official current per-document limit, the historic limit was 20 MB per map; publishing problems were reported for single documents of about 30-100 MB), the estimated size per model with textures and portrait, and how many fit. Track the running size with `python3 tools/sc2model/check_size_budget.py <map or mod>` and warn at the budget (default 30 MB). Prefer compressed textures and `.ogg` for audio.
- Tools for creating/exporting `.m3`: `Solstice245/m3studio` (Blender add-on, work-in-progress, Blender 4.5 LTS, not Blender 5.0). The old `SC2Mapster/m3addon` is obsolete.
- A `CModel` refers to the imported `.m3` through `Model value="Assets\..."`. A unit actor refers to the `CModel`. The generator has to write all three, plus the file itself.
- Preload: `Preload.xml` supports `<Asset path= Type="Image"/>`, `<Actor id/>`, `<Unit id/>`, `<Sound id/>`. **(unverified)** whether custom actors or imported assets must be listed there.

## 4. Licensing and credits
- Blizzard's Custom Game Acceptable Use Policy allows use of SC2 assets inside SC2 custom maps, but the creator warrants that the content does not infringe third-party rights, and must not recreate Blizzard's own SC2 missions.
- Sources allowed: own-made models, or models with a clear licence that allows reuse (record licence, author, URL). Ripped models/textures/music from other games or from third parties without permission are not allowed. Community resources (Hive, SC2Mapster) need a per-resource licence check.
- Credits: add author, licence and source to the map description or a credits list. Record in the design note `ASSET <file> :: author :: licence :: source URL`.

## 5. Choosing: compose or import
| Situation | Prefer |
|---|---|
| A stock model already fits the role and silhouette | stock model, maybe tint/scale |
| A new look from stock parts (armour, weapons, glow, aura) | compose (attachments, tint, scale, add-ons) |
| A truly new shape/creature/building no stock model resembles | import a licensed model |
| No licensed model available | say so and ask; do not silently use a stock retint and call it new |
| File budget tight or dependency risk | compose |

## 6. Validation
- The editor reports `CActorDoodad[<id>] Model produces empty (zero) bounds`. In Kessel's Rest the cause was hand-placed `SmokeStack_*` actors: their `CModel` points at particle-only `Assets\Effects\Neutral\SmokeStack_*\*.m3` files, and no Blizzard ladder or campaign map places them. Rule: only use doodad types Blizzard maps place (`tools/lib/sc2forge/data/blizzard_doodads.json`, `BLOCKED_DOODADS`, check `doodad_types` GEN-DOOD-01). **Heuristic (unverified):** an effect-only model (under `Assets\Effects\`, no mesh) used as a doodad or as a unit's main model gives empty bounds.
- Model resolution: every `Model value=` path exists in the stock data or in the map's imports; every `CActorModel`/`CActorUnit` `Model` link resolves to a `CModel`.
- Missing Desc: the message `UI: Failed to locate specified Desc [PremiumIcon]` was traced to Blizzard's lobby layouts, most likely from the game client, not from a StarSkillForge map (check `ui_layout_refs`). Do not attribute it to custom models without evidence.
- Archive: imported files must be inside the MPQ with the exact path and case used by the data. `(listfile)` must list them.

## 7. Checks (static, the library should implement)
| Check | FAILs when |
|---|---|
| `model_refs` | a `CModel` path is neither a stock asset (known names list) nor present in the map archive's imports |
| `actor_model_link` | a `CActorUnit`/`CActorModel` references a `CModel` that does not exist; a `CUnit` has no unit actor |
| `empty_bounds_models` | a placed doodad/unit uses a model known to have zero bounds (blocked list) or an effect-only model |
| `attach_site_ops` | an attachment actor has no attach site operation, or uses a site op that does not exist |
| `death_art` | a custom unit/building actor has no normal death model/effect and no `DEATH_FALLBACK` line |
| `portrait_form` | the portrait model does not match the world model form |
| `import_formats` | an imported file has a disallowed extension (`.png`, `.jpg`, ...) |
| `import_paths` | an imported texture/model is not under the path the data references |
| `import_budget` | imports exceed the size budget (planned; meanwhile run `tools/sc2model/check_size_budget.py`, warning only, default 30 MB) |
| `asset_license` | an imported asset has no `ASSET` line with licence/author/source |
| `doodad_types` | (existing) blocked doodad types or types Blizzard maps never place |
| `model_variety` | too many repeated identical doodads/models in one area (WARN) |
| `solid_look_pathing` | a visually solid rock/wall model without blocking pathing (existing doodad pathing checks) |

Proof level: static only; the visual result needs the editor and in-game view by the owner.

## 8. Pitfalls
- Using doodads Blizzard never places (`SmokeStack_*`): empty-bounds errors.
- Texture path mismatch after import: flat-coloured model.
- Site operation order changes the result; a missing attach query puts the part at 0,0,0.
- Wrong tint syntax (braces) taken from a third-party file.
- Attachment points differ per model: a head/weapon site may not exist on the base model.
- Forgetting the portrait or death model.
- Repeating the same doodads and giant rock formations everywhere.
- Visual rocks that are passable.
- Importing assets without a licence record.
- Exceeding the size budget with large textures, models, portraits or sounds without telling the user first.

## 9. Data editor essentials for the visual chain (learned from The Molt, 2026-12-09)
Details: StarSkillForge `docs/knowledge/sc2-data-editor-units.md`.
- A unit actor exists only if its own events create it. The templates do that with `UnitBirth.##unitName##` and the related events (slots 0-5; buildings also 74-82). On a clone parented on a stock actor, these arrive already resolved to the STOCK unit and must be re-pointed by index (Blizzard: CarrierInterceptorDummy). Otherwise you get the fallback sphere, two unit actors in one scope, and stock units with the clone's look.
- Model, portrait, wireframe, icons, sounds and death art stay the stock actor's when the clone's actor is parented on it. That is the safe default; override only what changes.
- Attachments: the unit actor sends `ActorCreation -> Create <attachment>`, and the attachment (`ModelAddition`, Host `_Selectable`) has `ActorOrphan -> Destroy`. Do not let attachments create themselves on `UnitBirth`.
- A concrete-parent `CModel` keeps the parent's path; `ScaleMin`/`ScaleMax` scale it. Scale outside 0.85-1.15 needs a reason, a visible cue, Heroic, scaled radii and a footprint (check `scale_justified`). Blizzard campaign maps never scale placed combat units or buildings outside about +-15 %.
- An invulnerable phase needs a visible cue on the unit, for example a shield attachment or a tint plus a name change, and a line that explains it (check `invulnerable_cue`).
- Checks: `unit_actor_wiring` and `scale_justified` alongside `custom_content`.


## State-change effects: onset, steady state, removal (shared-base Zerg mod playtest, 2026-12-15)
Every visual that marks a state change (a behaviour turning on or off: creep armour, a shield, a buff, a stance) needs three designed phases, not a switch:
- **Onset (0.5-1 s):** the change builds up where it comes from (for example goo seeping up from the feet), a short one-shot accent (splash or squelch, a stock effect model scaled down, fading in and destroying itself by timer), and the overlay fading in with a blend time (`SetTintColor r,g,b 0.8`, `SetOpacity 1 0.5`).
- **Steady state:** subtle and readable, no particle noise or flicker (a held tint or sheen, at most a slow pulse).
- **Removal (0.5-1 s):** the overlay blends back (same message with a blend time back to the unit's own value), and something is left behind or peels off (drops, a puddle on a stationary site `SOpAttachOriginStationary`) that fades and destroys itself.
- Wire it with actor events: `Behavior.<id>.On` / `Behavior.<id>.Off` (or birth/death), `TimerSet <s> <name>` + `TimerExpired; TimerName <name>`, tint/opacity/scale blends; attachments end with `ActorOrphan -> Destroy` and a timer `Destroy`. Stock models only unless an import is licensed; validate every model id.
- Check: `tools/checks/check_mod.py` GEN-MOD-10 fails a behaviour-driven look change without an Off event, without a 0.5-1 s blend back, or with an onset attachment that is never destroyed.
- Proof level: static. Whether `Behavior.<id>.On/Off` fire on validator enable/disable (not only on create/destroy) is unverified until seen in game.

