# Legacy of the Void melee (current) — internal tech reference
Generated from repo data (`data/techtrees.json` + `techtree.ability_links/research_links`).Format: Ability -> Unit -> Research -> Research building. `innate` = no research gate.

## Terran roster (38)
Armory, Banshee, Barracks, BarracksReactor, BarracksTechLab, Battlecruiser, Bunker, CommandCenter, Cyclone, EngineeringBay, Factory, FactoryReactor, FactoryTechLab, FusionCore, Ghost, GhostAcademy, Hellion, HellionTank, Liberator, Marauder, Marine, Medivac, MissileTurret, OrbitalCommand, PlanetaryFortress, Raven, Reaper, Refinery, SCV, SensorTower, SiegeTank, Starport, StarportReactor, StarportTechLab, SupplyDepot, Thor, VikingFighter, WidowMine

### Terran abilities (60)
| Ability | Unit | Research | Building |
|---|---|---|---|
| AdvancedBallistics | Liberator | LiberatorAGRangeUpgrade | StarportTechLab |
| ArmSiloWithNuke | GhostAcademy | innate | - |
| AssaultMode | VikingFighter | innate | - |
| BansheeCloak | Banshee | BansheeCloak | StarportTechLab |
| BarracksReactorMorph | FactoryReactor | innate | - |
| BarracksTechLabMorph | FactoryTechLab | innate | - |
| BuildAutoTurret | Raven | innate | - |
| BunkerTransport | Bunker | innate | - |
| CaduceusReactor | Medivac | MedivacCaduceusReactor | StarportTechLab |
| CalldownMULE | OrbitalCommand | innate | - |
| ChannelSnipe | Ghost | innate | - |
| CombatShield | Marine | ShieldWall | BarracksTechLab |
| CommandCenterTransport | CommandCenter | innate | - |
| ConcussiveShells | Marauder | PunisherGrenades | BarracksTechLab |
| CorvidReactor | Raven | RavenCorvidReactor | StarportTechLab |
| DurableMaterials | Raven | DurableMaterials | StarportTechLab |
| EMP | Ghost | innate | - |
| FactoryReactorMorph | BarracksReactor | innate | - |
| FactoryTechLabMorph | BarracksTechLab | innate | - |
| GhostCloak | Ghost | PersonalCloaking | GhostAcademy |
| HiSecAutoTracking | MissileTurret | HiSecAutoTracking | EngineeringBay |
| HyperflightRotors | Banshee | BansheeSpeed | StarportTechLab |
| Hyperjump | Battlecruiser | BattlecruiserEnableSpecializations | FusionCore |
| InfernalPreIgniter | Hellion | HighCapacityBarrels | FactoryTechLab |
| KD8Charge | Reaper | innate | - |
| LiberatorAGTarget | Liberator | innate | - |
| LiberatorMorphtoAG | Liberator | LiberatorMorph | StarportTechLab |
| LockOn | Cyclone | innate | - |
| MagFieldAccelerator | Cyclone | CycloneRapidFireLaunchers | FactoryTechLab |
| MedivacHeal | Medivac | innate | - |
| MedivacSpeedBoost | Medivac | MedivacIncreaseSpeedBoost | StarportTechLab |
| MedivacTransport | Medivac | innate | - |
| MoebiusReactor | Ghost | GhostMoebiusReactor | GhostAcademy |
| MorphToHellion | HellionTank | innate | - |
| MorphToHellionTank | Hellion | innate | - |
| NeosteelFrame | CommandCenter | NeosteelFrame | EngineeringBay |
| NitroPacks | Reaper | ReaperSpeed | BarracksTechLab |
| RavenScramblerMissile | Raven | innate | - |
| RavenShredderMissile | Raven | innate | - |
| ReactorMorph | BarracksReactor | innate | - |
| Repair | SCV | innate | - |
| SalvageEffect | Bunker | innate | - |
| ScannerSweep | OrbitalCommand | innate | - |
| SiegeMode | SiegeTank | innate | - |
| SmartServos | Hellion | SmartServos | FactoryTechLab |
| StarportReactorMorph | BarracksReactor | innate | - |
| StarportTechLabMorph | BarracksTechLab | innate | - |
| Stimpack | Marine | Stimpack | BarracksTechLab |
| StimpackMarauder | Marauder | Stimpack | BarracksTechLab |
| SupplyDepotLower | SupplyDepot | innate | - |
| SupplyDrop | OrbitalCommand | innate | - |
| TacNukeStrike | Ghost | innate | - |
| TechLabMorph | BarracksTechLab | innate | - |
| TerranBuildingArmor | CommandCenter | TerranBuildingArmor | EngineeringBay |
| ThorAPMode | Thor | innate | - |
| UpgradeToOrbital | CommandCenter | innate | - |
| UpgradeToPlanetaryFortress | CommandCenter | innate | - |
| WidowMineAttack | WidowMine | innate | - |
| WidowMineBurrow | WidowMine | DrillClaws | FactoryTechLab |
| Yamato | Battlecruiser | BattlecruiserEnableSpecializations | FusionCore |

### Terran research (37)
| Research | Building | Affected units | Abilities |
|---|---|---|---|
| BansheeCloak | StarportTechLab | Banshee | BansheeCloak |
| BansheeSpeed | StarportTechLab | Banshee | HyperflightRotors |
| BattlecruiserEnableSpecializations | FusionCore | Battlecruiser | Hyperjump, Yamato |
| CycloneRapidFireLaunchers | FactoryTechLab | Cyclone | MagFieldAccelerator |
| DrillClaws | FactoryTechLab | WidowMine | WidowMineBurrow |
| DurableMaterials | StarportTechLab | Raven | DurableMaterials |
| GhostMoebiusReactor | GhostAcademy | Ghost | MoebiusReactor |
| HiSecAutoTracking | EngineeringBay | MissileTurret | HiSecAutoTracking |
| HighCapacityBarrels | FactoryTechLab | Hellion | InfernalPreIgniter |
| LiberatorAGRangeUpgrade | StarportTechLab | Liberator | AdvancedBallistics |
| LiberatorMorph | StarportTechLab | Liberator | LiberatorMorphtoAG |
| MedivacCaduceusReactor | StarportTechLab | Medivac | CaduceusReactor |
| MedivacIncreaseSpeedBoost | StarportTechLab | Medivac | MedivacSpeedBoost |
| NeosteelFrame | EngineeringBay | CommandCenter | NeosteelFrame |
| PersonalCloaking | GhostAcademy | Ghost | GhostCloak |
| PunisherGrenades | BarracksTechLab | Marauder | ConcussiveShells |
| RavenCorvidReactor | StarportTechLab | Raven | CorvidReactor |
| ReaperSpeed | BarracksTechLab | Reaper | NitroPacks |
| ShieldWall | BarracksTechLab | Marine | CombatShield |
| SmartServos | FactoryTechLab | Hellion, HellionTank, Thor, VikingFighter | SmartServos |
| Stimpack | BarracksTechLab | Marine, Marauder | Stimpack, StimpackMarauder |
| TerranBuildingArmor | EngineeringBay | CommandCenter | TerranBuildingArmor |
| TerranInfantryArmorsLevel1 | EngineeringBay | Marine, Marauder, Reaper, Ghost | - |
| TerranInfantryArmorsLevel2 | EngineeringBay | Marine, Marauder, Reaper, Ghost | - |
| TerranInfantryArmorsLevel3 | EngineeringBay | Marine, Marauder, Reaper, Ghost | - |
| TerranInfantryWeaponsLevel1 | EngineeringBay | Marine, Marauder, Reaper, Ghost | - |
| TerranInfantryWeaponsLevel2 | EngineeringBay | Marine, Marauder, Reaper, Ghost | - |
| TerranInfantryWeaponsLevel3 | EngineeringBay | Marine, Marauder, Reaper, Ghost | - |
| TerranShipWeaponsLevel1 | Armory | VikingFighter, Medivac, Liberator, Banshee, Raven, Battlecruiser | - |
| TerranShipWeaponsLevel2 | Armory | VikingFighter, Medivac, Liberator, Banshee, Raven, Battlecruiser | - |
| TerranShipWeaponsLevel3 | Armory | VikingFighter, Medivac, Liberator, Banshee, Raven, Battlecruiser | - |
| TerranVehicleAndShipArmorsLevel1 | Armory | Hellion, HellionTank, WidowMine, Cyclone, SiegeTank, Thor, VikingFighter, Medivac, Liberator, Banshee, Raven, Battlecruiser | - |
| TerranVehicleAndShipArmorsLevel2 | Armory | Hellion, HellionTank, WidowMine, Cyclone, SiegeTank, Thor, VikingFighter, Medivac, Liberator, Banshee, Raven, Battlecruiser | - |
| TerranVehicleAndShipArmorsLevel3 | Armory | Hellion, HellionTank, WidowMine, Cyclone, SiegeTank, Thor, VikingFighter, Medivac, Liberator, Banshee, Raven, Battlecruiser | - |
| TerranVehicleWeaponsLevel1 | Armory | Hellion, HellionTank, WidowMine, Cyclone, SiegeTank, Thor | - |
| TerranVehicleWeaponsLevel2 | Armory | Hellion, HellionTank, WidowMine, Cyclone, SiegeTank, Thor | - |
| TerranVehicleWeaponsLevel3 | Armory | Hellion, HellionTank, WidowMine, Cyclone, SiegeTank, Thor | - |

## Zerg roster (39)
Baneling, BanelingNest, BroodLord, Corruptor, CreepTumorQueen, Drone, EvolutionChamber, Extractor, GreaterSpire, Hatchery, Hive, Hydralisk, HydraliskDen, InfestationPit, Infestor, Lair, Larva, LurkerDenMP, LurkerMP, Mutalisk, NydusCanal, NydusCanalAttacker, NydusNetwork, Overlord, OverlordTransport, Overseer, Queen, Ravager, Roach, RoachWarren, SpawningPool, SpineCrawler, Spire, SporeCrawler, SwarmHostMP, Ultralisk, UltraliskCavern, Viper, Zergling

### Zerg abilities (60)
| Ability | Unit | Research | Building |
|---|---|---|---|
| AdrenalGlands | Zergling | zerglingattackspeed | SpawningPool |
| AmorphousArmorcloud | Infestor | innate | - |
| BlindingCloud | Viper | innate | - |
| BuildNydusCanal | NydusNetwork | innate | - |
| BurrowBanelingDown | Baneling | Burrow | Lair |
| BurrowCreepTumorDown | CreepTumorQueen | Burrow | Lair |
| BurrowDroneDown | Drone | Burrow | Lair |
| BurrowHydraliskDown | Hydralisk | Burrow | Lair |
| BurrowInfestorDown | Infestor | Burrow | Lair |
| BurrowLurkerMPDown | LurkerMP | Burrow | Lair |
| BurrowQueenDown | Queen | Burrow | Lair |
| BurrowRavagerDown | Ravager | Burrow | Lair |
| BurrowRoachDown | Roach | Burrow | Lair |
| BurrowUltraliskDown | Ultralisk | Burrow | Lair |
| BurrowZerglingDown | Zergling | Burrow | Lair |
| CausticSpray | Corruptor | innate | - |
| CentrifugalHooks | Baneling | CentrificalHooks | BanelingNest |
| ChitinousPlating | Ultralisk | ChitinousPlating | UltraliskCavern |
| Contaminate | Overseer | innate | - |
| DiggingClaws | LurkerMP | DiggingClaws | LurkerDenMP |
| Explode | Baneling | innate | - |
| FungalGrowth | Infestor | innate | - |
| GenerateCreep | Overlord | innate | - |
| GlialReconstitution | Roach | GlialReconstitution | RoachWarren |
| GroovedSpines | Hydralisk | EvolveGroovedSpines | HydraliskDen |
| HydraliskFrenzy | Hydralisk | innate | - |
| InfestorEnsnare | Infestor | innate | - |
| MetabolicBoost | Zergling | zerglingmovementspeed | SpawningPool |
| MorphToBaneling | Zergling | innate | - |
| MorphToBroodLord | Corruptor | innate | - |
| MorphToLurker | Hydralisk | innate | - |
| MorphToOverseer | Overlord | innate | - |
| MorphToRavager | Roach | innate | - |
| MorphToSwarmHostBurrowedMP | SwarmHostMP | innate | - |
| MorphToTransportOverlord | Overlord | overlordtransport | Lair |
| MuscularAugments | Hydralisk | EvolveMuscularAugments | HydraliskDen |
| NeuralParasite | Infestor | NeuralParasite | InfestationPit |
| NydusCanalTransport | NydusNetwork | innate | - |
| NydusWormTransport | NydusCanal | innate | - |
| OverlordTransport | Overlord | innate | - |
| OverseerMorphtoOverseerSiegeMode | Overseer | innate | - |
| ParasiticBomb | Viper | innate | - |
| PathogenGlands | Infestor | InfestorEnergyUpgrade | InfestationPit |
| PneumatizedCarapace | Overlord | overlordspeed | Lair |
| RavagerCorrosiveBile | Ravager | innate | - |
| SapStructure | Baneling | innate | - |
| SpawnChangeling | Overseer | innate | - |
| SpawnLarva | Queen | innate | - |
| SpawnLocustsTargeted | SwarmHostMP | innate | - |
| SpineCrawlerUproot | SpineCrawler | innate | - |
| SporeCrawlerUproot | SporeCrawler | innate | - |
| Transfusion | Queen | innate | - |
| TunnelingClaws | Roach | TunnelingClaws | RoachWarren |
| UpgradeToGreaterSpire | Spire | innate | - |
| UpgradeToHive | Lair | innate | - |
| UpgradeToLair | Hatchery | innate | - |
| UpgradeToLurkerDen | HydraliskDen | innate | - |
| ViperConsumeStructure | Viper | innate | - |
| VolatileBurstBuilding | Baneling | innate | - |
| Yoink | Viper | innate | - |

### Zerg research (29)
| Research | Building | Affected units | Abilities |
|---|---|---|---|
| Burrow | Lair | Baneling, CreepTumorQueen, Drone, Hydralisk, Infestor, LurkerMP, Queen, Ravager, Roach, Ultralisk, Zergling | BurrowBanelingDown, BurrowCreepTumorDown, BurrowDroneDown, BurrowHydraliskDown, BurrowInfestorDown, BurrowLurkerMPDown, BurrowQueenDown, BurrowRavagerDown, BurrowRoachDown, BurrowUltraliskDown, BurrowZerglingDown |
| CentrificalHooks | BanelingNest | Baneling | CentrifugalHooks |
| ChitinousPlating | UltraliskCavern | Ultralisk | ChitinousPlating |
| DiggingClaws | LurkerDenMP | LurkerMP | DiggingClaws |
| EvolveGroovedSpines | HydraliskDen | Hydralisk | GroovedSpines |
| EvolveMuscularAugments | HydraliskDen | Hydralisk | MuscularAugments |
| GlialReconstitution | RoachWarren | Roach | GlialReconstitution |
| InfestorEnergyUpgrade | InfestationPit | Infestor | PathogenGlands |
| NeuralParasite | InfestationPit | Infestor | NeuralParasite |
| TunnelingClaws | RoachWarren | Roach | TunnelingClaws |
| ZergFlyerArmorsLevel1 | Spire | Overlord, Overseer, Mutalisk, Corruptor, BroodLord, Viper | - |
| ZergFlyerArmorsLevel2 | Spire | Overlord, Overseer, Mutalisk, Corruptor, BroodLord, Viper | - |
| ZergFlyerArmorsLevel3 | Spire | Overlord, Overseer, Mutalisk, Corruptor, BroodLord, Viper | - |
| ZergFlyerWeaponsLevel1 | Spire | Mutalisk, Corruptor, BroodLord, Viper | - |
| ZergFlyerWeaponsLevel2 | Spire | Mutalisk, Corruptor, BroodLord, Viper | - |
| ZergFlyerWeaponsLevel3 | Spire | Mutalisk, Corruptor, BroodLord, Viper | - |
| ZergGroundArmorsLevel1 | EvolutionChamber | Zergling, Baneling, Roach, Ravager, Hydralisk, LurkerMP, Infestor, SwarmHostMP, Ultralisk, Queen | - |
| ZergGroundArmorsLevel2 | EvolutionChamber | Zergling, Baneling, Roach, Ravager, Hydralisk, LurkerMP, Infestor, SwarmHostMP, Ultralisk, Queen | - |
| ZergGroundArmorsLevel3 | EvolutionChamber | Zergling, Baneling, Roach, Ravager, Hydralisk, LurkerMP, Infestor, SwarmHostMP, Ultralisk, Queen | - |
| ZergMeleeWeaponsLevel1 | EvolutionChamber | Zergling, Baneling, Roach, Ravager, Ultralisk | - |
| ZergMeleeWeaponsLevel2 | EvolutionChamber | Zergling, Baneling, Roach, Ravager, Ultralisk | - |
| ZergMeleeWeaponsLevel3 | EvolutionChamber | Zergling, Baneling, Roach, Ravager, Ultralisk | - |
| ZergMissileWeaponsLevel1 | EvolutionChamber | Queen, Hydralisk, LurkerMP, Mutalisk | - |
| ZergMissileWeaponsLevel2 | EvolutionChamber | Queen, Hydralisk, LurkerMP, Mutalisk | - |
| ZergMissileWeaponsLevel3 | EvolutionChamber | Queen, Hydralisk, LurkerMP, Mutalisk | - |
| overlordspeed | Lair | Overlord | PneumatizedCarapace |
| overlordtransport | Lair | Overlord | MorphToTransportOverlord |
| zerglingattackspeed | SpawningPool | Zergling | AdrenalGlands |
| zerglingmovementspeed | SpawningPool | Zergling | MetabolicBoost |

## Protoss roster (36)
Adept, Archon, Assimilator, Carrier, Colossus, CyberneticsCore, DarkShrine, DarkTemplar, Disruptor, FleetBeacon, Forge, Gateway, HighTemplar, Immortal, Mothership, Nexus, Observer, Oracle, OracleStasisTrap, Phoenix, PhotonCannon, Probe, Pylon, RoboticsBay, RoboticsFacility, Sentry, ShieldBattery, Stalker, Stargate, Tempest, TemplarArchive, TwilightCouncil, VoidRay, WarpGate, WarpPrism, Zealot

### Protoss abilities (37)
| Ability | Unit | Research | Building |
|---|---|---|---|
| AdeptPhaseShift | Adept | innate | - |
| ArchonWarp | DarkTemplar | innate | - |
| Blink | Stalker | BlinkTech | TwilightCouncil |
| Charge | Zealot | Charge | TwilightCouncil |
| ChronoBoostEnergyCost | Nexus | innate | - |
| DarkTemplarBlink | DarkTemplar | DarkTemplarBlinkUpgrade | DarkShrine |
| EnergyRecharge | Nexus | innate | - |
| ExtendedThermalLance | Colossus | ExtendedThermalLance | RoboticsBay |
| Feedback | HighTemplar | innate | - |
| ForceField | Sentry | innate | - |
| GraviticDrive | WarpPrism | GraviticDrive | RoboticsBay |
| GravitonBeam | Phoenix | innate | - |
| GravitonCatapult | Carrier | CarrierLaunchSpeedUpgrade | FleetBeacon |
| GuardianShield | Sentry | innate | - |
| Hallucination | Sentry | haltech | CyberneticsCore |
| MassRecall | Mothership | innate | - |
| MorphBackToGateway | WarpGate | innate | - |
| MothershipCloak | Mothership | innate | - |
| NexusMassRecall | Nexus | innate | - |
| ObserverGraviticBooster | Observer | ObserverGraviticBooster | RoboticsBay |
| ObserverMorphtoObserverSiege | Observer | innate | - |
| OracleRevelation | Oracle | innate | - |
| OracleStasisTrapActivate | OracleStasisTrap | innate | - |
| OracleStasisTrapBuild | Oracle | innate | - |
| OracleWeapon | Oracle | innate | - |
| PhasingMode | WarpPrism | innate | - |
| PhoenixRangeUpgrade | Phoenix | PhoenixRangeUpgrade | FleetBeacon |
| PsiStorm | HighTemplar | PsiStormTech | TemplarArchive |
| PurificationNova | Disruptor | innate | - |
| PurificationNovaMorph | Disruptor | innate | - |
| PurificationNovaTargeted | Disruptor | innate | - |
| ResonatingGlaives | Adept | AdeptPiercingAttack | TwilightCouncil |
| ShieldBatteryRechargeEx5 | ShieldBattery | innate | - |
| TemporalField | Mothership | innate | - |
| UpgradeToWarpGate | WarpGate | WarpGateResearch | CyberneticsCore |
| VoidRaySwarmDamageBoost | VoidRay | innate | - |
| WarpPrismTransport | WarpPrism | innate | - |

### Protoss research (27)
| Research | Building | Affected units | Abilities |
|---|---|---|---|
| AdeptPiercingAttack | TwilightCouncil | Adept | ResonatingGlaives |
| BlinkTech | TwilightCouncil | Stalker | Blink |
| CarrierLaunchSpeedUpgrade | FleetBeacon | Carrier | GravitonCatapult |
| Charge | TwilightCouncil | Zealot | Charge |
| DarkTemplarBlinkUpgrade | DarkShrine | DarkTemplar | DarkTemplarBlink |
| ExtendedThermalLance | RoboticsBay | Colossus | ExtendedThermalLance |
| GraviticDrive | RoboticsBay | WarpPrism | GraviticDrive |
| ObserverGraviticBooster | RoboticsBay | Observer | ObserverGraviticBooster |
| PhoenixRangeUpgrade | FleetBeacon | Phoenix | PhoenixRangeUpgrade |
| ProtossAirArmorsLevel1 | CyberneticsCore | Phoenix, Oracle, VoidRay, Tempest, Carrier, Mothership, WarpPrism, Observer | - |
| ProtossAirArmorsLevel2 | CyberneticsCore | Phoenix, Oracle, VoidRay, Tempest, Carrier, Mothership, WarpPrism, Observer | - |
| ProtossAirArmorsLevel3 | CyberneticsCore | Phoenix, Oracle, VoidRay, Tempest, Carrier, Mothership, WarpPrism, Observer | - |
| ProtossAirWeaponsLevel1 | CyberneticsCore | Phoenix, Oracle, VoidRay, Tempest, Carrier, Mothership, WarpPrism, Observer | - |
| ProtossAirWeaponsLevel2 | CyberneticsCore | Phoenix, Oracle, VoidRay, Tempest, Carrier, Mothership, WarpPrism, Observer | - |
| ProtossAirWeaponsLevel3 | CyberneticsCore | Phoenix, Oracle, VoidRay, Tempest, Carrier, Mothership, WarpPrism, Observer | - |
| ProtossGroundArmorsLevel1 | Forge | Zealot, Adept, Stalker, Sentry, HighTemplar, DarkTemplar, Archon, Immortal, Colossus, Disruptor | - |
| ProtossGroundArmorsLevel2 | Forge | Zealot, Adept, Stalker, Sentry, HighTemplar, DarkTemplar, Archon, Immortal, Colossus, Disruptor | - |
| ProtossGroundArmorsLevel3 | Forge | Zealot, Adept, Stalker, Sentry, HighTemplar, DarkTemplar, Archon, Immortal, Colossus, Disruptor | - |
| ProtossGroundWeaponsLevel1 | Forge | Zealot, Adept, Stalker, Sentry, HighTemplar, DarkTemplar, Archon, Immortal, Colossus, Disruptor | - |
| ProtossGroundWeaponsLevel2 | Forge | Zealot, Adept, Stalker, Sentry, HighTemplar, DarkTemplar, Archon, Immortal, Colossus, Disruptor | - |
| ProtossGroundWeaponsLevel3 | Forge | Zealot, Adept, Stalker, Sentry, HighTemplar, DarkTemplar, Archon, Immortal, Colossus, Disruptor | - |
| ProtossShieldsLevel1 | Forge | Probe, Zealot, Adept, Stalker, Sentry, HighTemplar, DarkTemplar, Archon, Immortal, Colossus, Disruptor, Observer, WarpPrism, Phoenix, Oracle, VoidRay, Tempest, Carrier, Mothership | - |
| ProtossShieldsLevel2 | Forge | Probe, Zealot, Adept, Stalker, Sentry, HighTemplar, DarkTemplar, Archon, Immortal, Colossus, Disruptor, Observer, WarpPrism, Phoenix, Oracle, VoidRay, Tempest, Carrier, Mothership | - |
| ProtossShieldsLevel3 | Forge | Probe, Zealot, Adept, Stalker, Sentry, HighTemplar, DarkTemplar, Archon, Immortal, Colossus, Disruptor, Observer, WarpPrism, Phoenix, Oracle, VoidRay, Tempest, Carrier, Mothership | - |
| PsiStormTech | TemplarArchive | HighTemplar | PsiStorm |
| WarpGateResearch | CyberneticsCore | WarpGate | UpgradeToWarpGate |
| haltech | CyberneticsCore | Sentry | Hallucination |
