---
name: sc2-custom-models
description: Use when giving a StarCraft II unit, building, doodad or effect a custom look in StarSkillForge - editor-composed models (actor attachments, attach sites, scaling, tint, model swaps, particle add-ons, death/birth animations, portrait), importing assets (.m3/.m3a/.dds, paths, size limits, licensing/credits), validating that models resolve (no empty-bounds errors), and deciding between composing and importing.
---

> **Examples are for learning, never for copying.** Do not copy layout, terrain, story, names, numbers or triggers from any example mission, note or case (good or bad). Take only the principle. Accidentally reusing a few general ideas is fine.

# StarCraft II: custom models (composed and imported) (StarSkillForge)

For Blender viewing, texture inspection, previews, measurements, import and export, follow the [Blender workflow](../../docs/knowledge/blender-workflow.md).

## Loading screens for test maps
Every model test map needs a loading screen, like any other map (`GEN-LOADING-01`). The forge builders add one automatically; for a direct archive build use `sc2forge.loading_screen.apply`. See the [loading screen API](../../docs/api.md#loading-screens-gen-loading-01).

Content rules for units and abilities: see `sc2-new-content`. File-level work: see `sc2-editor`.

Proof level: from Blizzard GameData (read locally) and public editor guides. Not tested in the SC2 Editor or in game. Items marked **(unverified)** were not confirmed.

## 0. Two meanings of "custom model"
- **Composed in the editor**: existing Blizzard models combined through actors, attach sites, scale, tint, swaps and particle add-ons. No file import. The look is new, the geometry is stock.
- **Imported**: a new `.m3` model (with `.dds` textures and optional `.m3a` animations) shipped inside the map archive.
- Choose deliberately and record `VISUAL <id> :: composed|imported :: parts :: reason`. Imports are allowed and wanted when they raise quality (see licensing in section 4).
- Prefer a new model per custom object and per mission; declare `MODEL_PROVENANCE: <id> :: new|reused :: <source> :: <similarity judgement>` in the brief and reuse a look only with a `MODEL_REUSE` story-fit justification (MIS-CUSTOM-07). A shielded custom Protoss unit/structure on an imported `.m3` must carry the stock dynamic shield attach in the model: Ref_Shield point on a Vol_Shield bone with a spherical attachment volume (ATVL); a point name alone still errors in game (`protoss_shield_attach` parses the structure, MIS-CUSTOM-08).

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
- Use defined attach methods in LaunchAttachQuery and site operations (AMFilterWeaponLeft, not WeaponLeft); plant attached parts on the host body mesh and run tools/checks/checks_attachment_return.py (GEN-COMPOSE-12, GEN-COMPOSE-13).
- Forgetting the portrait or death model.
- Repeating the same doodads and giant rock formations everywhere.
- Visual rocks that are passable.
- Importing assets without a licence record.
- Exceeding the size budget with large textures, models, portraits or sounds without telling the user first.

## 9. Data editor essentials for the visual chain (learned from The Molt, 2026-12-09)
Details: StarSkillForge `docs/knowledge/sc2-data-editor-units.md`.
- A unit actor exists only if its own events create it. The templates do that with `UnitBirth.##unitName##` and the related events (slots 0-5; buildings also 74-82). On a clone parented on a stock actor, these arrive already resolved to the STOCK unit and must be re-pointed by index (Blizzard: CarrierInterceptorDummy). Otherwise you get the fallback sphere, two unit actors in one scope, and stock units with the clone's look.
- A clone whose actor is parented on a stock actor inherits that actor's model, portrait, wireframe, icons, sounds and death art. Override these for every custom model, imported or composed: give it its own button icon, 140x140 wireframe and group icon, portrait, unit responses and death sound (GEN-ASSET-01). Weapon and armor info icons still come from the race's matching upgrade type (GEN-UPGRADE-01).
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


## Kitbashing from in-game models
Building a new look **purely in the editor from stock models, with nothing imported**. This is part of modelling: a new creature or building can be assembled from parts of existing in-game models. Mechanics of attachments: section 2.

### Before building
- Present **2-3 concepts with images** (thumbnails of the candidate host and parts, or a rough composition render) and let the user choose before building the full version.
- Ask the intended size (for units, with a size sheet beside stock units; see `skills/sc2-model-building/SKILL.md`) and make the selection circle, footprint and radius match it.

### Composition
- **Host model + attached stock models** on **named attach points** (Origin, Center, Head, Weapon, Weapon Left/Right, Hardpoint, Overhead, ...). Attachments go on attach points, **not on arbitrary bones**; if the host lacks the needed point, the part lands in the wrong place (or at 0,0,0).
- Shape the result with **scale** (per axis), **rotation and local offsets**, **tint**, **model swaps** and **particle add-ons**. Keep the host at scale 1 where possible so children inherit no unintended distortion; otherwise account for inherited scale.
- Keep the parts **inside the selection radius** (and the footprint for buildings), so the visible shape and the selection match.
- Asymmetric stock parts cannot always be mirrored (negative scale can invert normals); check left/right silhouettes.
- Variants of known stock objects use the stock model of their namesake (scaled or squashed as needed) and keep its silhouette; render a side-by-side preview with the namesake and the siblings from the same morph chain (GEN-COMPOSE-10).
- If a composed building's placement ghost must show the finished look, set its CActorUnit PlacementModel to a single merged, licensed model containing every visible finished part, at the same origin, facing and scale (GEN-COMPOSE-11).
- Custom range indicators appear only while the owner selects the structure, or only to a player placing a building other than a creep tumor; they never appear on the minimap unless documented as a public radar (GEN-RANGE-01).
- Reuse the **stock Build/Birth, Death and Portrait models** of a similar stock building or unit, and clean up attachments on death (`ActorOrphan -> Destroy`). If no fitting death model exists, say that the preview only fades out.

### Animation
- **Animation always comes from the host model.** Attached parts move **rigidly with their attach point**; they cannot play their own walk or attack cycle independently (they can play their own idle/loop such as breathing if the part has one).
- Pick a host whose **animation set fits** the new unit or building: Stand, Walk, Attack, Death, Birth, and Burrow/Unburrow where needed. List the host's sequences and attach points before choosing.

### Data checks
- **Verify that every referenced stock model path exists in the current client.** Stock model data may point to newer variants (e.g. `*Ex1.m3`); a path that does not resolve gives a fallback model.
- **Terrain-material doodads** (e.g. ground cracks) sample the **map terrain texture**, so their contrast against creep or ground is only visible in game; name this as an open point.
- Check the composition in the editor and in game; Blender approximations of the composition are not in-game proof.

### Cost
- A kitbash adds only **a few KB of data** (actor, model and site-operation entries) and uses **no import budget**, because the models are already in the game.
- **Runtime cost grows with the number of attached models per instance**: a few dozen instances are usually fine, hundreds at once may stutter on weaker machines (not measured; say so).

### Review
- Send a preview (images from several views including top-down and game camera, and a video of Birth/Stand/Work or Walk/Attack/Death where they exist) of every finished intermediate version, with a labelled parts sheet showing which stock model each part comes from.
- Static checks are not proof; report honestly what was only checked statically.

## Composing from stock models (no imports): quality standard
Quality standard for looks built only in the editor from stock models: `docs/knowledge/sc2-stock-composition.md` (`GEN-COMPOSE-01`..`09` in `docs/rules/general.md`), with a pre-delivery checklist. In short:
- Actor operations act on the **whole model**; single body parts cannot be enlarged or hidden without importing an edited model. Without imports, hide unwanted parts **below the terrain or inside/behind other parts**, attach wanted parts, or scale whole models. Hidden parts can show at cliff edges and ramps or be pushed out by animations, and shadow and selection bounds follow the whole model.
- List the **host's animations and attach points** before choosing it; left/right attach points can have different rotations (rotate mirrored parts per side); parts on `Ref_Origin` can look detached in Walk, Attack or Burrow.
- Measure the **true height** (bounds times scale, top above ground), use a size sheet with stock units, and match selection circle, radii and footprint; verify stock model paths (variant redirects); portraits do not inherit the world-model tint.
- The result must read as a **new creature**, not a stock unit with parts glued on: silhouette new, seams hidden, parts grown in, spike directions consistent, fan-shaped spikes checked for a sail/wing look.
- Buildings: compare with the most similar stock race building (one image) in construction, stand, death and decay; stock construction sequence; real stock death model; height, saturation, centre mass, material read, creep and organic ground.
- Static checks and Blender renders are not editor or in-game proof.

## Unit portrait models
For custom `.m3` unit portraits (looping sequences, single-quad emissive background pattern, no team colour, `envi` lighting instead of `LITE`, unique animation header IDs, no layer aliasing or zeroed copies, track `fend`, `CameraPortrait` framing zoomed in on the face like stock unit portraits, for example the Hydralisk (head fills most of the tall frame, face readable in a slight half-profile, not a wide head-and-torso shot, not over-cropped, no empty headroom above the head: the head reaches the top edge like stock portraits, at most about 5% of the frame height empty above it, measured on a tall-aspect render against a stock portrait) Portrait look rules: normal maps with readable macro forms (macro/micro ratio >= 0.45, `GEN-PORTRAIT-21`), envi reflection plus envi mask with Fresnel for wet skin (`GEN-PORTRAIT-22`), material flags 0x4 unfogged, 0x8 two_sided, 0x10 unshaded (`GEN-PORTRAIT-23`), additive emissive eyes only if the design has eyes (`GEN-PORTRAIT-24`), triangles and UV space focused on the head/bust with >80% UV fill (`GEN-PORTRAIT-25`), no baked internal lights and a varied palette (`GEN-PORTRAIT-26`), idle loops of 3-6 s with clearly visible motion (`GEN-PORTRAIT-27`), and the engine limits (Blinn-Phong style shader, no PBR, no subsurface scattering; `GEN-PORTRAIT-28`), and reference before stock lessons: check the creature's own reference or design before applying any stock-derived look lesson, which adapts to the design and never adds, removes or reshapes anatomy against it (`GEN-PORTRAIT-29`, manual review); the face focal point (eyes, or the maw/main facial feature for eyeless creatures) sits at about 0.40-0.45 of the frame height (`GEN-PORTRAIT-08`)., budget, test maps, real-stock comparison images, teeth/mouth detail, and keeping the accepted look in technical fix passes), follow `docs/knowledge/sc2-portrait-models.md` (`GEN-PORTRAIT-01`..`13`) and run `python3 tools/sc2model/portrait_check.py <Portrait>.m3`.

## Burrowed and mode-switching custom models
Every custom imported model, and every composed model whose attached parts move, follows the visible-burrow rule
(GEN-MODEL-BURROW-01) and the symmetry rule for mode switches (GEN-MODEL-SYMMETRY-01): review the final burrowed,
sieged, morphed or transformed states and the transitions from the front and from above. For imported models run
`python3 tools/sc2model/portrait_check.py <Unit>.m3 --unit`. See docs/knowledge/sc2-m3-animation-design.md.
