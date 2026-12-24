# Arcade / custom-game patterns (StarCraft II)

Optional design patterns for StarCraft II Arcade and custom games, grouped by type. Use them as a menu of ideas. They are
**options, not templates or requirements**: a good custom game may mix types, leave out any pattern here, or work in a way no
popular map does. The user's request and the Design Note decide the design. Popular maps are named only as examples of a type;
no third-party map content (layouts, numbers, names of units, scripts) is reproduced here.

## Evidence level

Everything below comes from public guides, Arcade genre listings and map pages (see Sources), **not from play sessions**.
None of these patterns has been tested in StarCraft II by this forge. Treat "what makes it work" statements as hypotheses to
check in a playtest. Popularity is estimated from rating counts on Arcade genre listings.

## Technical options and limits

- The data editor allows custom units, weapons, abilities, behaviors, upgrades, actors and models; Galaxy scripting and GUI
  triggers drive logic.
- Dialogs and UI layouts can show shops, offer panels, scoreboards and role panels.
- Banks store persistent player data (progression, unlocks). Bank data can be lost or reset, so persistence should tolerate
  missing or empty banks.
- Leaderboards, and game attributes and variants in the lobby, support modes and difficulties.
- Published Arcade maps have upload limits and moderation.

## Options that apply across types

- A readable core loop of a few repeated decisions (position, composition, buy, combine, send), often with auto-battling units.
- A fixed rhythm such as deploy timers, rounds, waves or day/night cycles, with tier progression that paces the game.
- Team coordination through shared income or map control.
- Late tiers or fixed ends that finish long games, and comeback options for trailing players.
- Difficulty scaled to the player count, difficulty levels or mutators.
- Long-term progression (ranks, unlocks) as optional replay value.

## Patterns per type

| Type (examples) | Core loop | Options seen in popular maps | Pitfalls to watch | Feasibility |
|---|---|---|---|---|
| Tug of war / auto-battle lane (Direct Strike, Desert Strike, Colonial Line Wars) | Build or buy units that deploy on a timer and fight automatically; push to the enemy base | Positioning and composition without micro; team income from map control; tier unlocks; sell refunds; late tiers end games | Air-only waves that fail to kill bases; units whose value needs manual casting; early units falling off; hidden alternate units | Excellent; unit creation in regions, periodic deploy, orders |
| Send wars (Nexus Wars, Tech Wars 2) | Income grows over time; spend on units sent down lanes or on upgrades and income; leaked units damage the enemy | Send-vs-upgrade dilemma | Income snowball; unclear send feedback | Excellent |
| Builder auto-spawn strategy (Castlefight SCII) | Build structures that spawn units automatically; destroy the enemy castle | Macro without micro | Snowball, stalemates | Excellent |
| Tower defense: combination, lottery, versus (Element TD, Lottery Defence, Squadron TD, Line Tower Wars) | Place or draw towers/units, combine them, survive waves; in versus variants also send pressure | Combinations and recipes; random draws for variety; co-op roles; long-term progression; army vs. income balance | Draw RNG without mitigation; opaque recipes; late-game performance | Excellent; dialogs for lottery and combination UI |
| Survival / base defense (Random Base Defender, Zombie World, Mineralz Evolution) | Build a base or walls, survive waves | Day building and night waves; role split; random unit pools; difficulty levels and mutators | Difficulty not scaled to players; griefing by walling teammates | Excellent |
| Hero siege / hero survival (CP2) | Choose a hero, level by kills, defend a main base, clear enemy bases and bosses | Revival with penalty; difficulty by player count; collectibles; leaderboards | Hero imbalance; harsh death penalties | Excellent |
| RPG (Renegade QRPG, Neostar RPG, Crash RPG) | Quests, levels, loot, persistent progression | Banks for progression | Grind, content volume | Good; tolerate missing banks |
| Arena (Marine Arena, Micro Tournament, Zealot Frenzy) | Heroes or units fight, earn money, buy mercenaries or upgrades | Counter relationships, team formats | Spawn camping, snowball | Excellent |
| Auto battler / deck (SC Tavern Battle) | Buy and combine units or cards between rounds, auto battle | Short decision phases | RNG deciding matches | Good |
| Strategy / territory (Empire Builder, Risk, Galactic Empires) | Territory, production, conquest, sometimes diplomacy | Long-term planning | Slow pacing | Good |
| Social deduction (Phantom Mode, Mafia) | Hidden roles, alliances, deduction while playing | Hidden information plus RTS skill | One role dominating decisions; hidden information leaking through UI | Medium |
| ARAM-like (single-lane hero brawl) | Heroes fight on one lane | - | No specific popular map verified | Optional type |

## Sources

Read 24 December 2026. Guides and listings; none of this was verified by play.

- SC2 Arcade home: https://sc2arcade.com/
- Genre pages: https://sc2arcade.com/map/genre/tower-defense , https://sc2arcade.com/map/genre/tug-of-war , https://sc2arcade.com/map/genre/survival , https://sc2arcade.com/map/genre/rpg , https://sc2arcade.com/map/genre/arena , https://sc2arcade.com/map/genre/strategy , https://sc2arcade.com/map/genre/other
- Direct Strike guide: https://log.havrlant.cz/starcraft-direct-strike/
- Desert Strike guide: https://www.reddit.com/r/starcraft/comments/534lpb/arcade_desert_strike_guide/
- Lottery Defence: https://sc2arcade.com/map/1/221545
- CP2: https://sc2arcade.com/map/1/263158/
- Mineralz Evolution: https://sc2arcade.com/map/1/344126/
- Marine Arena: https://sc2arcade.com/map/2/185332
- Phantom Mode guide: https://www.reddit.com/r/PhantomMode/comments/9bzhhh/phantom_mode_guidelong/
- Nexus Wars (search listing only): https://sc2arcade.com/map/1/365115/
- Galaxy script: https://s2editor-guides.readthedocs.io/New_Tutorials/03_Trigger_Editor/058_GalaxyScript/
