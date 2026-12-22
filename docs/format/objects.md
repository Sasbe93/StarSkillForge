# Objects

XML `<PlacedObjects Version="27">` with `ObjectUnit` (`UnitType=`), `ObjectDoodad` (`Type=`), `ObjectPoint`
(`Type="StartLoc"` or `Normal`) and in campaign maps `ObjectCamera`.

Conventions seen in every editor-saved map:
- `Id` is a unique random 32-bit number (editor output), not a sequence.
- Neutral units (minerals, geysers, rocks, towers) have **no** `Player` attribute; owned units have `Player="1"`...
- Unit `Position` z is 0 (the unit stands on the ground); doodad z is the absolute ground height at that spot
  (for example 9.93 on level 2).
- Resources and rocks often carry `<Flag Index="ForcePlacement" Value="1"/>`.
- Doodads may have `TintColor`, `Pitch`, `Roll`, `Variation`, non-uniform `Scale`.
- Start locations: `ObjectPoint Type="StartLoc"`; MapInfo player entries reference their `Id`.
