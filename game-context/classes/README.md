# Game Classes & Methods

Raw lists of every runtime type and Obj-C method found inside `bulletecho` v7.11.1.

> Source: symbol strings lifted directly from the main executable using IDA MCP — `ctti::pretty_function::type()` template-signature strings (for C++ types), the Obj-C class/method runtime tables, and a raw string sweep for the `BE::` / `ZF3::` namespaces.

## Dumps in this folder

| File | What | Count |
|------|------|-------|
| [objc_game.txt](objc_game.txt) | Obj-C classes **belonging to the game** (ZF* prefix) with every selector and its address | 5 classes · 93 methods |
| [ctti_types.txt](ctti_types.txt) | Distinct C++ types used by the engine, extracted from `ctti::pretty_function` | 722 types |
| [be_all.txt](be_all.txt) | Raw string sweep for anything starting with `BE::` (classes, enums, fields, methods) | 719 entries |
| [zf_all.txt](zf_all.txt) | Raw string sweep for the ZeptoLab `ZF3::` framework | 8 entries |
| [gns_all.txt](gns_all.txt) | Valve GameNetworkingSockets (uses `CMsgSteam*` prefix — no hits in `GNS::`) | 0 |

## Obj-C glue layer (ZF*)

The binary is a C++ game; Objective-C is only used as an iOS platform bridge. There are only 5 game-owned Obj-C classes:

| Class | Purpose | Methods |
|-------|---------|---------|
| `ZFApplicationDelegate` | `UIApplicationDelegate` — launch, remote notifications, URL opens, audio-session interruptions, iCloud KVS | 18 |
| `ZFViewController` | Root `GLKViewController` — GL draw loop, touch dispatch, Apple Sign-In | 22 |
| `ZFIosHttpDelegate` | `NSURLSession` delegate used for **all** game HTTP; exposes `followRedirects` / `ignoreSslErrors` flags | 15 |
| `ZFStoreKitWorker` | `SKPaymentTransactionObserver` + `SKProductsRequestDelegate` — IAP pipeline | 29 |
| `ZFAVAudioPlayerDelegate` | `AVAudioPlayerDelegate` — finish/interruption callbacks | 9 |

Full selector list with addresses: [objc_game.txt](objc_game.txt).

Noteworthy selectors for traffic analysis and tweaking:

- [`-[ZFIosHttpDelegate startRequest:withCallback:policy:threadType:services:timeout:startTime:]`](objc_game.txt#L47) — entry point for every outbound request (returns a C++ struct via x8, do **not** swizzle directly — see [tweak/Tweak.mm](../../tweak/Tweak.mm))
- [`-[ZFIosHttpDelegate URLSession:dataTask:didReceiveResponse:completionHandler:]`](objc_game.txt#L36) / `:didReceiveData:` — response sniff point
- [`-[ZFStoreKitWorker onSucceededTransaction:]`](objc_game.txt#L59) / `onFailedTransaction:` / `onRestoredTransaction:` — IAP result surface
- [`+[ZFViewController instance]`](objc_game.txt#L88) — singleton accessor

## ZeptoLab framework (`ZF3::`)

Generic cross-platform services shared with other ZeptoLab titles:

| Symbol | Role |
|--------|------|
| `ZF3::Services` | Service locator / DI root |
| `ZF3::EventBus` | Pub/sub event bus |
| `ZF3::IPreferences` | Persistent key-value store (save-file layer) |
| `ZF3::HttpResponse` | Result type returned to `ZFIosHttpDelegate` callback |
| `ZF3::Haptic::Fallback` | Software haptic fallback |
| `ZF3::Any::Holder` | Type-erased value wrapper |
| `ZF3::NavMeshVersion::VER_1_0` | NavMesh format version tag |
| `ZF3::Notification::Category` | Push/local notification category enum |

## Bullet Echo C++ engine (`BE::BattleCore::*`)

ZeptoLab's in-house engine (the `jet` ECS: see `jet::Entity`, `jet::Entities`, `jet::Queue`) drives Bullet Echo's gameplay. Structure:

### Top-level game flow

| Namespace | Role |
|-----------|------|
| `BE::BattleBuilder` | Builds a battle scene from the match config |
| `BE::MatchFlow::*` | Match lifecycle state machine: `Search`, `Joining`, `LoadingLevel`, `Battle`, `DropScreening`, `Finished`, `Canceling`, `JoiningCustomLobbyMatch`, `StartingCustomLobbyMatch`, `TeamLeaderSearch`, `TeamMemberSearch`, `WaitForPredefinedMatch`, `PreparingNewbie` |
| `BE::MatchServerAccessor::Protocol` | Wire protocol selector for match server |

### ECS components (state on entities)

Components are the *data*. Highlights with what their synced fields control:

| Component | Key synced fields | What it controls |
|-----------|-------------------|------------------|
| `Ability`, `AbilitySlot`, `AbilityCaster` | `phaseState`, `cooldownStartAt`, `chargedAbility`, `slots`, `enabled` | Hero ability system |
| `Apt`, `AptSlot` | `activePhase`, `chargedApt` | Objective-round mechanics (extraction rounds, holy bomb, ward, revive) |
| `Arc`, `ArrowsHailDestinationSelector` | `depth`, `arrowsFallTime`, `tensionEndTime` | Chain-arc damage & Freyja arrows-rain targeting |
| `AudibleEvent`, `AudibleMeleeEvent`, `AudibleShootEvent`, `AudibleStepEvent`, `DroneFieldAudibleEvent` | `maxRadius`, `maxVelocity`, `shotTime`, `hasSilencer`, `landCoatingType` | Hearing / noise propagation |
| `BattleArea`, `BattleStatistics`, `Director`, `DeathCircle`, `CompetitiveTeam` | `phase`, `fightStart`, `aliveRecord`, `standingPlace` | Match director, death-circle, placement |
| `BlueCircleGateway` | — | Safe-zone edge gateway |
| `BombPlantZone`, `BombPlanter`, `BombDeminer`, `PlantedBomb`, `PublicPlantedBomb`, `OwnedBomb`, `LostBomb` | `enabled`, `plantStartTime`, `plantDuration`, `bomb` | Plant/defuse mode |
| `BotProxyService`, `BotProxyServiceWithNavMeshVersion<ZF3::NavMeshVersion::VER_1_0>`, `DebuggedBot` | goal weights, path, `enemyVisible`, `enemyAudible`, `targetEnemy` | AI bots (remote-service client + debug view) |
| `Bullet`, `BulletObstacle`, `Projectile`, `Shoot` | `enabled`, `activated` | Bullets / projectiles |
| `Burnable`, `Burning`, `FireGrass`, `FireMolotov`, `FireTrace` | `burningStartTime`, `forcedAt` | Fire / burn DoT |
| `Capsule`, `CollectableItem`, `HealthHeap` | `openedAt`, `collected`, `appliedMaxHpFactor` | Loot drops |
| `ClientConnection`, `ClueObject`, `ClueMethods` | — | Clue/hint markers |
| `ControllableMovable`, `ExternalAssistedMovement`, `AttachedRelocator`, `ContinuousRelocator` | `movementControlEnabled`, `rotatingControlEnabled`, `enableAutoRun` | Movement-control toggles |
| `CustomObject`, `DisguiseObject`, `Disguiser` | `disguised`, `willDisguiseAt`, `object` | Stalker-style disguise |
| `DashMethods`, `DashHit` | — | Dash mechanics & dash-hit events |
| `DeathmatchPlayer` | `phase` (Deathcam/Dropscreen/OutOfRespawns), `respawnsUsed`, `usedCharacters` | DM mode per-player state |
| `Drone`, `DroneCommander`, `DroneField`, `DroneModule`, `DronePassiveModule`, `DroneModuleChainArc`, `DroneVirtualReviver` | `alive`, `enabled`, `restoreState`, `activatedAt`, `state` (`ExplosionFieldRevealed`) | Drone hero / tech |
| `Explosion`, `Landmine`, `LightningBall`, `ArrowsHail*`, `LightningBallDestinationSelector` | `isActivated`, `isArmed`, `isDetected`, `isNeutralized` | Placed / area effects |
| `ExtractionDirector`, `ExtractionPlayer`, `ExtractionStatus`, `ExtractionSurvivor`, `ExtractionSample`, `ExtractionMarker`, `ExtractionEvacuationZone`, `ExtractionAnnouncement`, `ExtractionLog` | `roundIndex`, `evacuatedAt`, `leftTargetCount`, `state`, `type` | Extraction (PvE rounds) mode — most complex state |
| `EscortTargetActivationZone`, `EscortTargetSpawnZone` | `isActive` | Escort-target objective |
| `Grass`, `GrassTrampler`, `GrassMethods` | `enabled`, `hidedByGrass`, `isOnGrass` | Foliage concealment |
| `GravityMethods`, `GravitySource`, `GravitySphere` | — | Gravity wells |
| `HasCharges`, `ChargesMethods` | `chargeState` | Item charges |
| `Hearer`, `HearingMethods` | `enabled` | Hearing target |
| `Hit`, `Hitable`, `Impact`, `DashHit` | `enabled`, `lastHitDirection` | Hit resolution |
| `Hook`, `HookAim`, `HookMethods` | `state` (`HookState`) | Grappling-hook ability |
| `InfectionZone`, `InfectionMethods` | — | Infection zones (zombie-gas / plague) |
| `InputIgnoredEvent`, `InputService` | — | Input gating |
| `Interactive`, `Interactor`, `ItemCollector`, `ItemMethods` | `enabled`, `interactionStartedTimestamp`, `targetInteractive`, `collectStartedTimestamp`, `targetItem` | Interact / collect UX |
| `InvalidPortalHint`, `Portal`, `PortalAbility`, `PortalLink`, `PortalSpear`, `PortalMethods`, `PortalAbilityMethods` | `connectedEntity`, `launchingRocket`, `portalEntity` | Portal / teleport ability |
| `LocomotiveTrainCar`, `Railway`, `TrainCar`, `TrainMethods` | `lastHornActivationTime`, `stopPoint` | Train map objects |
| `MeleeFighter`, `MeleeMethods` | `attackStartTime` | Melee |
| `MoleTrail`, `MoleMethods` | `isInsideEnvironment`, `isInsideGrass` | Mole-dig movement |
| `MovableShield`, `BarrierShieldedUnit`, `ShieldWall`, `ShieldMethods`, `ThrowingShield` | `state`, `interferenceStartTime` | Shields |
| `NavigationAreaTransformed`, `NetworkService` | — | Navmesh & network plumbing |
| `NewbieHintMarker`, `HintMethods`, `TutorialBattleStartedEvent`, `TutorialDirector`, `TutorialObjectMarker`, `MetaTutorialStep`, `MetaWeaponTutorialStep` | `forceRule`, `tutorialStepProgress` | Tutorial system |
| `OverheatWeapon`, `TensionableWeapon`, `Weapon`, `WeaponWithStock`, `WeaponEnemyEffect` | `weaponState`, `temperature`, `boosts`, `shotsInMagazine`, `shotsInStock`, `reloadStartTime`, `tensionBeginTime` | Weapons |
| `PhysicalObstacle`, `PhysicalSensor`, `PhysicalSimulated`, `PhysicsService`, `InteriorPhysicsService` | `enabled`, `simulationCategory` | Physics |
| `Player`, `PlayerDef`, `PlayerStatistics`, `PlayerAuthData`, `PublicUnit`, `Unit`, `UnitTombstone`, `UnitSpeedup` | `playerState`, `curControlledUnit`, `curTeamId`, `killCount`, `deathCount`, `knockdownTime`, `unitExists` | Player & unit state |
| `Resurrected`, `Resurrector`, `ResurrectionMethods`, `RevivableKnockdowned`, `Reviver`, `ReviveMethods` | `state`, `startedAt`, `revivable`, `knockdowned`, `reviveDuration` | Knockdown/revive |
| `RevealZone`, `RevealMethods` | — | Reveal zones |
| `SandboxWeaponAttachments`, `SandboxMethods` | `attachments` | Sandbox / test mode |
| `ServerErrors` | `errors` (multimap<int, ErrorMeta>) | Error surfacing |
| `Shooter`, `ShootMethods`, `ShootIntentCheckService` | `activeWeapon`, `lastShotTime`, `shootingEnabled`, `reloadingEnabled`, `shootThroughGeometry`, `shootWithoutTargetsOnSight` | Shooting / **server-side fire intent validation** |
| `SpeechBubbleMarker`, `Spray`, `SprayMethods`, `CommunicationMethods` | — | Voice / emote / spray |
| `Statable`, `StatsChangable`, `StatsChange`, `StatsMethods` | `stats` (`StatsKit`), `mergedStatsChanges` | Stat system |
| `Summon`, `SummonerMethods`, `Turret`, `TurretMethods` | `state`, `alive` | Summonables (pets, turrets) |
| `TargetDriver`, `Team`, `TeamMethods`, `TeamFilter` | — | Team management |
| `Trigger*` (see *Trigger taxonomy* below) | various | Affect / ability trigger system |
| `Visible`, `VisibleFollower`, `VisibleGeometry`, `VisionMethods`, `Visioner` | `enabled`, `innerRadius`, `visibleThoughObstacleGroups`, `revealPower`, `hidePower`, `lookThroughGeometry` | **Vision / flashlight** — the wallhack attack surface |
| `ZombieDirector`, `ZombieNest`, `ZombieSpawnZone`, `ZombieMethods` | `delayCooldownStartAt`, `startCooldownStartAt`, `state`, `active` | Zombie (PvE) waves |

### Trigger taxonomy (`BE::BattleCore::Trigger*`)

Fire-on-condition hooks used by the Affect / Apt / Ability system:

- Lifecycle: `TriggerOnce`, `TriggerEveryFrame`, `TriggerDestroy`, `TriggerCondition`, `TriggerFilter`, `TriggerCooldown`, `TriggerPriority`
- Combat: `TriggerAttack`, `TriggerWeaponHit`, `TriggerAnyDamageHit`, `TriggerArcHit`, `TriggerDashHit`, `TriggerEnemyShieldHit`, `TriggerImpact`, `TriggerWeaponOverheating`, `TriggerWeaponWarm`
- Movement/state: `TriggerArea`, `TriggerContactorArea`, `TriggerAreaContactType`, `TriggerAreaGroundType`, `TriggerBattle`, `TriggerBurning`, `TriggerInjured`, `TriggerKnocked`, `TriggerDashKnocked`, `TriggerRevived`, `TriggerUnderground`, `TriggerUnhooked`, `TriggerUnitLifeState`, `TriggerAbilityPhase`, `TriggerGravityZoneEnter`, `TriggerItemCollectingStarted`, `TriggerPortalUse`

### Event types (`BE::BattleCore::On*`)

One-shot events dispatched through `ZF3::EventBus`:

- Match: `OnClientConnected`, `OnClientAuthorized`, `OnClientDisconnected`, `OnRegisterPlayerRequest`, `OnRegisterSpectatorRequest`, `OnCreateBotRequest`, `OnIncomingMatchPacket`, `OnPlayerShouldBeDisconnected`, `OnSandboxCommand`
- Battle: `OnBombDefused`, `OnBombExplosion`, `OnBombPlantingStarted`, `OnContactChanged`, `OnEnemyShieldHit`, `OnGravityZoneEnter`, `OnHit`, `OnHPExpired`, `OnPortalUse`, `OnRevived`, `OnReviveMissed`, `OnUnhooked`, `OnUnitLostControl`, `OnStatsRecalculated`, `OnSyncGroupOwnerChanged`, `OnVisibleByGroupChanged`, `OnWeaponReloadStarted`
- Generic: `OnCreated<T>`, `OnDestroyed<T>`, `OnPresynced<T>`, `OnViewCreated`, `OnViewCreatedSpec<T>`
- UI-surfaced: `OnHighlightedEventComponent`, `OnOverheatMaxEventComponent`, `OnReloadedEventComponent`, `OnResurrectedEventComponent`, `OnResurrectionInterruptedEventComponent`, `OnReviveInterruptedEventComponent`, `OnRevivedEventComponent`
- Apt lifecycle: `OnAbilityActivePhase`, `OnAptCanceled<Type>`, `OnAptPhaseEnter<Type, Phase>`, `OnAptPhaseExit<Type, Phase>` — see [ctti_types.txt](ctti_types.txt#L164-L223) for every specialization

### Network sync model

Every networked field is instantiated through one template:

```
BE::BattleCore::OnComponentFieldSyncedImpl<Component, Container<T>, &Component::field>
```

Where `Container<T>` is one of:
- `Timestamped<T, void>` — single latest value + timestamp
- `DescreteTimeline<T, void[, tick_ms]>` — bucketed timeline (typically 400ms)

188 specializations in total — this is the authoritative enumeration of state replicated from server to client. See [ctti_types.txt lines 230-418](ctti_types.txt#L230-L418) for the full list.

> Practical consequence: any field **not** listed here is either client-local (safe to tweak — e.g. JSON config floats) or lives in the private `ClientPacket<...>` classes below (requires server collusion to spoof).

### Client → server packets

```
BE::BattleCore::ClientPacket<T>
```

with `T` ∈ `{AbilPacket, AuthPacket, CustomCommandPacket, InputPacket, ShootPacket}` plus `MovePacket`, `StateSyncPacket`, `SpectatorCommand`. Server-side validators live at `ShootIntentCheckService` + `BE::CoreTests::ShootIntentValidationTest::*` (11 named test predicates).

### Enums (`BE::*`)

Runtime string converters expose these enum names, giving a complete value surface:

| Enum | Values of note |
|------|----------------|
| `BE::AptType` | `ExtractionRoundCollectSample`, `ExtractionRoundDestroyNest`, `ExtractionRoundEscortTarget`, `ExtractionRoundEvacuation`, `ExtractionRoundKillBoss`, `ExtractionRoundZombie`, `ExtractionZombieSpawn`, `HolyBomb`, `MedicalStation`, `ReviveStation`, `ReviveUnit`, `Shadow`, `Ward`, `Unknown` |
| `BE::AbilityType` / `BE::AbilitySlotName` / `BE::AbilityPhaseName` | ability dispatch keys |
| `BE::AmmoType`, `BE::WeaponType`, `BE::WeaponAttachmentSlotType`, `BE::WeaponStatType`, `BE::WeaponStatCategory`, `BE::ShotType`, `BE::OverheatWeaponState` | weapons |
| `BE::UnitType`, `BE::UnitClass`, `BE::UnitName`, `BE::UnitBodyType`, `BE::VFXSkin` | hero / unit catalog |
| `BE::BoostName`, `BE::BoostRarity`, `BE::BoostSlot` | boost/perks |
| `BE::DroneType`, `BE::DroneModuleType` | drones |
| `BE::ZombieType`, `BE::ExtractionObjectiveType`, `BE::ExtractionRoundType`, `BE::CollectableItemType`, `BE::SupplyCrateType` | PvE modes |
| `BE::BotTemplateId` | bot archetype |
| `BE::LandCoatingType`, `BE::NavigationAreaType` | terrain |
| `BE::VisionHideMode`, `BE::VisionRevealMode`, `BattleCore::VisionObstacleGroup`, `BattleCore::GatheredStatus` | **vision pipeline** |
| `BE::TrainCarState`, `BE::TrainCarType` | train maps |
| `BE::ModeFamily`, `BE::GraphicsQuality`, `BE::HapticSource`, `BE::OperationType`, `BE::MetaTutorialStep`, `BE::MetaWeaponTutorialStep` | misc |
| `BE::Trait::{Activation, Area, Target, ValueType}` | trait scripting |
| `BE::GameResultPresenter::State` | end-of-match UI |
| `BE::NetworkMode`, `BE::NetworkLossMode`, `BE::ConnectionType` | networking |

### Protocol types

Protobuf-backed envelopes referenced by value through the ECS:

- `BEMatchProtocol::{BattleStarted, DropStateStarted, DropStateTimer, JoinMatchResponse, PlayLocalBattle}`
- `BEMetaProtocol::{GameResultEvent, GetCurrentMatch_Response, MatchFoundEvent, OkResponse, SearchMatch_Response, StartNewbieGame_Response, StartTeamMatch_Response}`

See [../server-comms.md](../server-comms.md) for the full meta/match protobuf wire format.

### Service / method-bag classes

C++ singletons that expose the public API surface (named `<Feature>Methods`):

`AbilityMethods`, `AbilitySetupMethods`, `AffectMethods`, `AptMethods`, `ArcMethods`, `BombMethods`, `BotMethods`, `BowMethods`, `BulletStormMethods`, `BumpMethods`, `ChargesMethods`, `ClueMethods`, `CommunicationMethods`, `ConnectionMethods`, `DamageMethods`, `DashMethods`, `DeathCircleMethods`, `DecoyMethods`, `DestinationSelectorMethods`, `DirectorMethods`, `DronePassiveModuleMethods`, `DroneMethods`, `EffectMethods`, `ExplosionMethods`, `ExtractionMethods`, `FireMethods`, `GeometryMethods`, `GrassMethods`, `GravityMethods`, `HearingMethods`, `HeatmapMethods`, `HintMethods`, `HookMethods`, `InfectionMethods`, `ItemMethods`, `LandmineMethods`, `LevelMethods`, `LightningBallMethods`, `MatchMethods`, `MeleeMethods`, `MobilityMethods`, `MoleMethods`, `MovableMethods`, `PiñataMethods`, `PlayerMethods`, `PoisonMethods`, `PortalAbilityMethods`, `PortalMethods`, `PrecalculatedVisibilityMethods`, `PresenterMethods`, `ProjectileMethods`, `PrototypeMethods`, `ResurrectionMethods`, `RevealMethods`, `ReviveMethods`, `SandboxMethods`, `ShieldMethods`, `ShootMethods`, `SoundMethods`, `SprayMethods`, `StateMethods`, `StatsMethods`, `SummonerMethods`, `TalentMethods`, `TeamMethods`, `ThrowingShieldMethods`, `TrainMethods`, `TriggerMethods`, `TurretMethods`, `UnitMethods`, `VisionMethods`, `ZombieMethods`.

Each is the entry point to mutate / query a feature area. For cheat purposes, the most relevant are:
- **`VisionMethods`** / **`PrecalculatedVisibilityMethods`** / **`RevealMethods`** — the wallhack surface
- **`ShootMethods`** + **`ShootIntentCheckService`** — shots are server-validated
- **`HearingMethods`** + **`AudibleEvent`** — what enemies can hear from you
- **`GrassMethods`**, **`FireMethods`** — foliage concealment / fire traces (overridable via JSON, see [../../tweak/json-keys.md](../../tweak/json-keys.md))

### Test predicates (server-side validation)

Strings named `BE::CoreTests::ShootIntentValidationTest::*` reveal the eleven shot-integrity checks the **server** runs on each `ShootPacket`:

```
lastShotTimeTest           — rate-limit (fire rate)
numShotsInSeriesTest       — burst length
shootIdTest                — monotonic shot ID
shootIntentMaxOutdateTest  — packet staleness
shootWithoutTargetTest     — target existence
shooterLocationFirstShotDelayAgoTest
shooterLocationStopShootingDelayAgoTest
steadyBreakTest            — moving/standing transition
timeCorrectionTest         — client-server clock drift
transformCorrectionTest    — position/rotation consistency
velocityRatioTest          — movement plausibility
```

> These run server-side. Client-only damage/fire-rate tweaks will be rejected.

## Recap — what's actually in the binary

- **5** Obj-C classes that belong to the game (everything else is Apple/third-party: Firebase, Pangle, UnityAds, IronSource, Vungle, Chartboost, Mintegral, etc.)
- **722** distinct C++ types referenced by `ctti::pretty_function`
- **~600** `BE::BattleCore::*` symbols (components, services, methods, events, enums, triggers)
- **188** `OnComponentFieldSyncedImpl<...>` specializations — the complete list of fields the server replicates
- **8** `ZF3::*` framework services
- **0** `GNS::*` symbols (Valve GameNetworkingSockets uses `CMsgSteam*` — already documented in [../../crypto/keys.md](../../crypto/keys.md))
