# Self-review - <map name>

<!-- Answer every question with concrete names, places and times from THIS map. tools/checks/check_self_review.py
     rejects missing, placeholder, generic or copied answers and answers that admit padding or check shortcuts. -->

1. What does the player see and hear in the first 30 seconds?
A:
2. What is the cheapest way to complete each objective with everything the player has (units, abilities, lift-off, transports)? When could it be done at the earliest?
A:
3. When does the enemy make first contact, from where, and with what?
A:
4. How does each difficulty change the game (name the numbers)?
A:
5. Does every enemy base gather and build? Which AI runs it, from which second?
A:
6. Which lines are voiced, by whom, and can any speaker die before speaking? For every speaker: does the portrait show their own race/faction, is the subtitle name title + proper name, and where is each major/recurring character introduced before they carry dialogue (MIS-VOICE-06, SPEAKERS registry)?
A:
7. What happens after victory and after defeat?
A:
8. Which spots could softlock or break the mission (blocked paths, dead quest targets, resources outside the playable area)?
A:
9. Which exceptions did you claim and why?
A:
10. What does the mission test run on this map prove, and what was its result or what must still be run?
A:
10. What was NOT tested in the editor or in game, and what must the user test?
A:
11. Why does each faction do what the mechanics demand, and where in game does the player learn it?
A:
12. Why must key targets survive, why is any target invulnerable or locked, and where in game does the player learn each?
A:
13. For every phase transition or completed objective set: what does the player see and hear in the next 60 seconds (proving no silent dead pause)?
A:
14. Which non-obvious mechanics exist (zone-stay, channelling, escorting, conditional drops or caps), and what concrete in-game effect, timer, or line teaches each?
A:
15. In the unit test map, are the summary and the compact result list readable at the same time without overlapping, and do full measured values go only to the log or bank (GEN-TEST-09)?
A:
16. Do independent unit test checks run in parallel without interfering, and what is the expected total runtime (GEN-TEST-10)?
A:
17. Is every command card compact, free of overlapping buttons and ordered by tech tier for each player and hero that can see it (GEN-UI-02)? Are production and construction buttons in a balanced block over the first two rows?
A:
18. Does every building morph show a cocoon or morph animation instead of an instant model swap (GEN-MORPH-03)?
A:
19. Does every variant of a known stock object keep its silhouette, and does the side-by-side preview show it distinct from its siblings (GEN-COMPOSE-10)?
A:
20. Does the AI log show every base's mineral and gas workers versus ideal, and was any base above ideal for more than about 60 seconds (GEN-AI-24)?
21. Does a logged game show that the superior AI keeps attacking, retargets destroyed targets and records every hold reason (GEN-AI-26)?
A:
21. If the map has allied players, do idle allied units make way without interrupting units that hold position, attack, gather or build (MIS-TEAM-02)?
    Can every custom unit, building and morph be produced through its real command-card button, are replaced stock units no longer producible, and does the unit test use the real production commands (GEN-PROD-01)?
A:
22. Are all passive abilities shown as passive buttons in Row 1, and do buff icons appear only for active temporary effects (GEN-UI-03)? Were inherited buttons that do not apply removed, and does every PASSIVE_OK entry document genuine intent? Does every custom model have its own button icon, wireframe and portrait (GEN-ASSET-01), and do its weapon and armor icons fit its race and attack type (GEN-UPGRADE-01)?
A:
23. Does every damaging custom unit or building show its damage in the unit info panel's weapon slot (GEN-UI-04)?
A:
- Were all inherited Requirements and Validators of cloned abilities reviewed, and was every cloned ability cast from each intended unit form (GEN-CLONE-01)?

- [ ] Loading art and custom models: the loading image is new for this mission with composition/colors distinct from the previous chapter (or its reuse has a declared story fit), every custom model is new or its reuse/similarity vs the previous mission and sibling objects is declared and story-fitting, and every shielded custom Protoss imported model carries Ref_Shield@Vol_Shield with an ATVL volume (MIS-SD-05, MIS-CUSTOM-07/08).
- [ ] Range indicators: checked with the owner, an ally and an enemy; selection and building placement show and remove them correctly, creep tumor placement does not show them, and they are absent from the minimap (GEN-RANGE-01).

- [ ] Flipbook/video portraits: the user chose the still and video routes from the options offered, and the recorded choices were followed (GEN-PORTRAIT-40).
- [ ] Portrait idle loops, every route: both ends match the approved still; measured loop seam and motion reported; no audio in the portrait copy; anatomy unchanged, camera locked, no flicker or colour drift; stronger-motion variant offered if too static (GEN-PORTRAIT-36..39).
