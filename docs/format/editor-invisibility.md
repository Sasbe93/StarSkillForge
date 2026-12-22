# Why Halvard Dust 1 showed no units or doodads in the editor

The map loaded in game with all objects, but the SC2 Editor showed none. Its `Objects` XML has the same schema and
version as Blizzard's. Differences to every editor-saved map, most likely first:

1. **No `.version` files at all** (Objects, Triggers, Regions, t3Terrain, MapInfo, DocumentInfo, GameData, GameText).
   Community reverse engineering says the editor reads the Objects/Regions/Triggers ones. This is the only difference
   that affects units and doodads together and not the game.
2. 23 objects owned by player 3, who is not defined in MapInfo.
3. Player 2's start location points to an object that does not exist.
4. Neutral objects with `Player="0"` and sequential ids (101, 102, ...), unlike editor output.
5. Different archive container (MPQ v1 vs the ladder maps' format 3 / 208-byte header).
6. Template leftovers (DocumentHeader name "CombatGroup", Korhal lighting on a Mar Sara map).

Items 2-4 cannot explain invisible doodads, so item 1 is the main suspect. **Unconfirmed**: cumulative diagnosis
copies D1 (version files only) to D5 (everything fixed) were sent to the user; the first copy that shows objects
names the cause. Update this file with the answer. Until then the library fixes all six, and
the checks `editor_structure` and `template_leftovers` test items 1-4 and 6; item 5 is handled by writing the format 3 container when StormLib is installed.
