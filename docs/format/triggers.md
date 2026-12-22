# Triggers that survive an editor save

The editor regenerates `MapScript.galaxy` from `Triggers` on every save. Logic that exists only in the script is
lost. Verified from Blizzard trigger XML (`Talv/sc2-data-trigger`) and melee maps:

```xml
<TriggerData>
    <Root>
        <Item Type="CustomScript" Id="A1B2C3D4"/>
        <Item Type="Trigger" Id="0F1E2D3C"/>
    </Root>
    <Element Type="CustomScript" Id="A1B2C3D4">
        <ScriptCode>
            ...galaxy functions, XML-escaped...
        </ScriptCode>
    </Element>
    <Element Type="Trigger" Id="0F1E2D3C">
        <Event Type="FunctionCall" Id="11111111"/>
        <Action Type="FunctionCall" Id="22222222"/>
    </Element>
    <Element Type="FunctionCall" Id="11111111">
        <FunctionDef Type="FunctionDef" Library="Ntve" Id="00000120"/>   <!-- Map Initialization event -->
    </Element>
    <Element Type="FunctionCall" Id="22222222">
        <FunctionDef Type="FunctionDef" Library="Ntve" Id="00000123"/>   <!-- Custom Script action -->
        <ScriptCode>
            vsf_MissionInit();
        </ScriptCode>
    </Element>
</TriggerData>
```
Names live in `TriggerStrings.txt` (`Trigger/Name/0F1E2D3C=Map Initialization`, `CustomScript/Name/A1B2C3D4=...`).
Melee setup actions are `Ntve` 00000143 (MeleeInitResources), 00000145 (MeleeInitUnits), 00000150 (MeleeInitAI),
00000148 (MeleeInitOptions). Whether the editor places a custom script block exactly where the library places it in
`MapScript.galaxy` is **unverified**; after an editor save the script is regenerated from these elements.

## AI
`MeleeInitAI()` starts the race melee AI for every computer player (MapInfo control type 2). Before it,
`PlayerSetDifficulty(p, d)` sets the level (1 very easy ... 7 elite, 8-10 cheaters). With
`include "TriggerLibs/AI"` the script can also call `AIStart(player, isCampaign, apm)`; campaign difficulties are
1 Casual, 2 Normal, 3 Hard, 4 Brutal.

## Voice
`Base.SC2Data/GameData/SoundData.xml`: `<CSound id="VSF_L01"><Category value="Dialogue"/><AssetArray
File="Assets\Sounds\VSF\L01.ogg"/></CSound>`; the ogg is imported at that path. Played with
`TransmissionSendForPlayer(players, TransmissionSourceFromUnitType("Marine", false), c_invalidPortraitId, "", "Talk",
SoundLink("VSF_L01", c_soundIndexAny), speaker, subtitle, 0.0, c_transmissionDurationAdd, true, 0)`.

## Difficulty dialog
`DialogCreate`, `DialogControlCreate(d, c_triggerControlTypeButton)`, `DialogControlSetPropertyAsText`,
`TriggerAddEventDialogControl(t, c_playerAny, c_invalidDialogControlId, c_triggerControlEventTypeClick)`,
`EventDialogControl()`. All exist in Blizzard's `natives.galaxy`.

## Melee maps
Every measured ladder map has exactly one trigger, "Melee Initialization": event `Ntve 00000120` and the actions
`Ntve 00000143`, `00000145`, `00000150`, `00000148` (resources, units, AI, options) - no custom script. The library's
`LadderProject` writes the same.
