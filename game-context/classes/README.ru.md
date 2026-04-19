# Классы и методы игры

Сырые списки всех runtime-типов и Obj-C методов, найденных внутри `bulletecho` v7.11.1.

> Источник: символьные строки, извлечённые напрямую из основного исполняемого файла через IDA MCP — строки сигнатур шаблонов `ctti::pretty_function::type()` (для C++-типов), Obj-C runtime-таблицы классов/методов, и сырой скан строк по namespace `BE::` / `ZF3::`.

## Дампы в этой папке

| Файл | Что | Количество |
|------|-----|------------|
| [objc_game.txt](objc_game.txt) | Obj-C классы **игры** (префикс ZF*) с каждым селектором и адресом | 5 классов · 93 метода |
| [ctti_types.txt](ctti_types.txt) | Уникальные C++-типы движка из `ctti::pretty_function` | 722 типа |
| [be_all.txt](be_all.txt) | Сырой скан по всему, начинающемуся с `BE::` (классы, enum'ы, поля, методы) | 719 записей |
| [zf_all.txt](zf_all.txt) | Сырой скан по ZeptoLab-фреймворку `ZF3::` | 8 записей |
| [gns_all.txt](gns_all.txt) | Valve GameNetworkingSockets (префикс `CMsgSteam*` — по `GNS::` совпадений нет) | 0 |

## Obj-C прослойка (ZF*)

Бинарник — это C++-игра; Objective-C используется только как мост к iOS-платформе. Игровых Obj-C классов всего 5:

| Класс | Роль | Методы |
|-------|------|--------|
| `ZFApplicationDelegate` | `UIApplicationDelegate` — запуск, remote-нотификации, открытие URL, прерывания аудио-сессии, iCloud KVS | 18 |
| `ZFViewController` | Корневой `GLKViewController` — GL draw-loop, диспетчер touch'ей, Apple Sign-In | 22 |
| `ZFIosHttpDelegate` | Делегат `NSURLSession`, используемый для **всех** HTTP-запросов игры; выставляет флаги `followRedirects` / `ignoreSslErrors` | 15 |
| `ZFStoreKitWorker` | `SKPaymentTransactionObserver` + `SKProductsRequestDelegate` — IAP-пайплайн | 29 |
| `ZFAVAudioPlayerDelegate` | `AVAudioPlayerDelegate` — колбэки завершения/прерывания | 9 |

Полный список селекторов с адресами: [objc_game.txt](objc_game.txt).

Ключевые селекторы для анализа трафика и твиков:

- [`-[ZFIosHttpDelegate startRequest:withCallback:policy:threadType:services:timeout:startTime:]`](objc_game.txt#L47) — точка входа для каждого исходящего запроса (возвращает C++-структуру через x8, **не** swizzle'ить напрямую — см. [tweak/Tweak.mm](../../tweak/Tweak.mm))
- [`-[ZFIosHttpDelegate URLSession:dataTask:didReceiveResponse:completionHandler:]`](objc_game.txt#L36) / `:didReceiveData:` — точка перехвата ответов
- [`-[ZFStoreKitWorker onSucceededTransaction:]`](objc_game.txt#L59) / `onFailedTransaction:` / `onRestoredTransaction:` — результат IAP
- [`+[ZFViewController instance]`](objc_game.txt#L88) — доступ к singleton

## Фреймворк ZeptoLab (`ZF3::`)

Общие кроссплатформенные сервисы, shared между тайтлами ZeptoLab:

| Символ | Роль |
|--------|------|
| `ZF3::Services` | Service locator / DI-корень |
| `ZF3::EventBus` | Pub/sub событийная шина |
| `ZF3::IPreferences` | Персистентное хранилище ключ-значение (слой сейва) |
| `ZF3::HttpResponse` | Тип результата, возвращаемый в колбэк `ZFIosHttpDelegate` |
| `ZF3::Haptic::Fallback` | Программный fallback для haptic |
| `ZF3::Any::Holder` | Обёртка type-erased значения |
| `ZF3::NavMeshVersion::VER_1_0` | Тег версии формата NavMesh |
| `ZF3::Notification::Category` | Enum категорий push/local-нотификаций |

## C++ движок Bullet Echo (`BE::BattleCore::*`)

Собственный движок ZeptoLab (ECS `jet`: `jet::Entity`, `jet::Entities`, `jet::Queue`) приводит геймплей Bullet Echo в движение. Структура:

### Общий flow матча

| Namespace | Роль |
|-----------|------|
| `BE::BattleBuilder` | Строит сцену боя из match-конфига |
| `BE::MatchFlow::*` | Стейт-машина жизненного цикла матча: `Search`, `Joining`, `LoadingLevel`, `Battle`, `DropScreening`, `Finished`, `Canceling`, `JoiningCustomLobbyMatch`, `StartingCustomLobbyMatch`, `TeamLeaderSearch`, `TeamMemberSearch`, `WaitForPredefinedMatch`, `PreparingNewbie` |
| `BE::MatchServerAccessor::Protocol` | Выбор wire-протокола match-сервера |

### ECS компоненты (состояние на сущностях)

Компоненты — это *данные*. Основное с описанием того, что контролируют их синкаемые поля:

| Компонент | Ключевые синкаемые поля | Что контролируют |
|-----------|--------------------------|------------------|
| `Ability`, `AbilitySlot`, `AbilityCaster` | `phaseState`, `cooldownStartAt`, `chargedAbility`, `slots`, `enabled` | Система абилок героев |
| `Apt`, `AptSlot` | `activePhase`, `chargedApt` | Механика раунд-целей (extraction-раунды, holy bomb, ward, revive) |
| `Arc`, `ArrowsHailDestinationSelector` | `depth`, `arrowsFallTime`, `tensionEndTime` | Chain-arc урон и таргетинг ливня стрел Freyja |
| `AudibleEvent`, `AudibleMeleeEvent`, `AudibleShootEvent`, `AudibleStepEvent`, `DroneFieldAudibleEvent` | `maxRadius`, `maxVelocity`, `shotTime`, `hasSilencer`, `landCoatingType` | Распространение слуха / шума |
| `BattleArea`, `BattleStatistics`, `Director`, `DeathCircle`, `CompetitiveTeam` | `phase`, `fightStart`, `aliveRecord`, `standingPlace` | Директор матча, круг смерти, места |
| `BlueCircleGateway` | — | Ворота безопасной зоны |
| `BombPlantZone`, `BombPlanter`, `BombDeminer`, `PlantedBomb`, `PublicPlantedBomb`, `OwnedBomb`, `LostBomb` | `enabled`, `plantStartTime`, `plantDuration`, `bomb` | Режим закладки/разминирования |
| `BotProxyService`, `BotProxyServiceWithNavMeshVersion<ZF3::NavMeshVersion::VER_1_0>`, `DebuggedBot` | веса целей, путь, `enemyVisible`, `enemyAudible`, `targetEnemy` | AI-боты (клиент remote-сервиса + debug-вью) |
| `Bullet`, `BulletObstacle`, `Projectile`, `Shoot` | `enabled`, `activated` | Пули / снаряды |
| `Burnable`, `Burning`, `FireGrass`, `FireMolotov`, `FireTrace` | `burningStartTime`, `forcedAt` | Огонь / burn DoT |
| `Capsule`, `CollectableItem`, `HealthHeap` | `openedAt`, `collected`, `appliedMaxHpFactor` | Дроп лута |
| `ClientConnection`, `ClueObject`, `ClueMethods` | — | Подсказки/clue-маркеры |
| `ControllableMovable`, `ExternalAssistedMovement`, `AttachedRelocator`, `ContinuousRelocator` | `movementControlEnabled`, `rotatingControlEnabled`, `enableAutoRun` | Переключатели контроля движения |
| `CustomObject`, `DisguiseObject`, `Disguiser` | `disguised`, `willDisguiseAt`, `object` | Маскировка в стиле Stalker |
| `DashMethods`, `DashHit` | — | Механика рывка и события его попадания |
| `DeathmatchPlayer` | `phase` (Deathcam/Dropscreen/OutOfRespawns), `respawnsUsed`, `usedCharacters` | Per-player стейт режима DM |
| `Drone`, `DroneCommander`, `DroneField`, `DroneModule`, `DronePassiveModule`, `DroneModuleChainArc`, `DroneVirtualReviver` | `alive`, `enabled`, `restoreState`, `activatedAt`, `state` (`ExplosionFieldRevealed`) | Герой с дроном / его tech |
| `Explosion`, `Landmine`, `LightningBall`, `ArrowsHail*`, `LightningBallDestinationSelector` | `isActivated`, `isArmed`, `isDetected`, `isNeutralized` | Размещённые / area-эффекты |
| `ExtractionDirector`, `ExtractionPlayer`, `ExtractionStatus`, `ExtractionSurvivor`, `ExtractionSample`, `ExtractionMarker`, `ExtractionEvacuationZone`, `ExtractionAnnouncement`, `ExtractionLog` | `roundIndex`, `evacuatedAt`, `leftTargetCount`, `state`, `type` | Режим Extraction (PvE-раунды) — самое сложное состояние |
| `EscortTargetActivationZone`, `EscortTargetSpawnZone` | `isActive` | Цель сопровождения |
| `Grass`, `GrassTrampler`, `GrassMethods` | `enabled`, `hidedByGrass`, `isOnGrass` | Маскировка в траве |
| `GravityMethods`, `GravitySource`, `GravitySphere` | — | Гравитационные колодцы |
| `HasCharges`, `ChargesMethods` | `chargeState` | Заряды предметов |
| `Hearer`, `HearingMethods` | `enabled` | Цель слуха |
| `Hit`, `Hitable`, `Impact`, `DashHit` | `enabled`, `lastHitDirection` | Разрешение попаданий |
| `Hook`, `HookAim`, `HookMethods` | `state` (`HookState`) | Крюк-гарпун |
| `InfectionZone`, `InfectionMethods` | — | Заражение (зомби-газ / чума) |
| `InputIgnoredEvent`, `InputService` | — | Блокировка ввода |
| `Interactive`, `Interactor`, `ItemCollector`, `ItemMethods` | `enabled`, `interactionStartedTimestamp`, `targetInteractive`, `collectStartedTimestamp`, `targetItem` | UX взаимодействия / сбора |
| `InvalidPortalHint`, `Portal`, `PortalAbility`, `PortalLink`, `PortalSpear`, `PortalMethods`, `PortalAbilityMethods` | `connectedEntity`, `launchingRocket`, `portalEntity` | Телепорт-абилка |
| `LocomotiveTrainCar`, `Railway`, `TrainCar`, `TrainMethods` | `lastHornActivationTime`, `stopPoint` | Поезд-объекты на картах |
| `MeleeFighter`, `MeleeMethods` | `attackStartTime` | Ближний бой |
| `MoleTrail`, `MoleMethods` | `isInsideEnvironment`, `isInsideGrass` | Подземное движение (крот) |
| `MovableShield`, `BarrierShieldedUnit`, `ShieldWall`, `ShieldMethods`, `ThrowingShield` | `state`, `interferenceStartTime` | Щиты |
| `NavigationAreaTransformed`, `NetworkService` | — | NavMesh и сетевая сантехника |
| `NewbieHintMarker`, `HintMethods`, `TutorialBattleStartedEvent`, `TutorialDirector`, `TutorialObjectMarker`, `MetaTutorialStep`, `MetaWeaponTutorialStep` | `forceRule`, `tutorialStepProgress` | Система туториалов |
| `OverheatWeapon`, `TensionableWeapon`, `Weapon`, `WeaponWithStock`, `WeaponEnemyEffect` | `weaponState`, `temperature`, `boosts`, `shotsInMagazine`, `shotsInStock`, `reloadStartTime`, `tensionBeginTime` | Оружие |
| `PhysicalObstacle`, `PhysicalSensor`, `PhysicalSimulated`, `PhysicsService`, `InteriorPhysicsService` | `enabled`, `simulationCategory` | Физика |
| `Player`, `PlayerDef`, `PlayerStatistics`, `PlayerAuthData`, `PublicUnit`, `Unit`, `UnitTombstone`, `UnitSpeedup` | `playerState`, `curControlledUnit`, `curTeamId`, `killCount`, `deathCount`, `knockdownTime`, `unitExists` | Состояние игрока и unit'а |
| `Resurrected`, `Resurrector`, `ResurrectionMethods`, `RevivableKnockdowned`, `Reviver`, `ReviveMethods` | `state`, `startedAt`, `revivable`, `knockdowned`, `reviveDuration` | Нок-даун/revive |
| `RevealZone`, `RevealMethods` | — | Зоны вскрытия |
| `SandboxWeaponAttachments`, `SandboxMethods` | `attachments` | Режим sandbox / тест |
| `ServerErrors` | `errors` (multimap<int, ErrorMeta>) | Отображение ошибок |
| `Shooter`, `ShootMethods`, `ShootIntentCheckService` | `activeWeapon`, `lastShotTime`, `shootingEnabled`, `reloadingEnabled`, `shootThroughGeometry`, `shootWithoutTargetsOnSight` | Стрельба / **серверная валидация fire-intent** |
| `SpeechBubbleMarker`, `Spray`, `SprayMethods`, `CommunicationMethods` | — | Голос / эмоут / спрей |
| `Statable`, `StatsChangable`, `StatsChange`, `StatsMethods` | `stats` (`StatsKit`), `mergedStatsChanges` | Система статов |
| `Summon`, `SummonerMethods`, `Turret`, `TurretMethods` | `state`, `alive` | Призывы (питомцы, турели) |
| `TargetDriver`, `Team`, `TeamMethods`, `TeamFilter` | — | Управление командами |
| `Trigger*` (см. *Таксономия триггеров* ниже) | разное | Система триггеров Affect/Apt/Ability |
| `Visible`, `VisibleFollower`, `VisibleGeometry`, `VisionMethods`, `Visioner` | `enabled`, `innerRadius`, `visibleThoughObstacleGroups`, `revealPower`, `hidePower`, `lookThroughGeometry` | **Зрение / фонарик** — поверхность атаки для воллхака |
| `ZombieDirector`, `ZombieNest`, `ZombieSpawnZone`, `ZombieMethods` | `delayCooldownStartAt`, `startCooldownStartAt`, `state`, `active` | Зомби-волны (PvE) |

### Таксономия триггеров (`BE::BattleCore::Trigger*`)

Fire-on-condition хуки, используемые системой Affect/Apt/Ability:

- Lifecycle: `TriggerOnce`, `TriggerEveryFrame`, `TriggerDestroy`, `TriggerCondition`, `TriggerFilter`, `TriggerCooldown`, `TriggerPriority`
- Бой: `TriggerAttack`, `TriggerWeaponHit`, `TriggerAnyDamageHit`, `TriggerArcHit`, `TriggerDashHit`, `TriggerEnemyShieldHit`, `TriggerImpact`, `TriggerWeaponOverheating`, `TriggerWeaponWarm`
- Движение/состояние: `TriggerArea`, `TriggerContactorArea`, `TriggerAreaContactType`, `TriggerAreaGroundType`, `TriggerBattle`, `TriggerBurning`, `TriggerInjured`, `TriggerKnocked`, `TriggerDashKnocked`, `TriggerRevived`, `TriggerUnderground`, `TriggerUnhooked`, `TriggerUnitLifeState`, `TriggerAbilityPhase`, `TriggerGravityZoneEnter`, `TriggerItemCollectingStarted`, `TriggerPortalUse`

### Типы событий (`BE::BattleCore::On*`)

Одноразовые события, рассылаемые через `ZF3::EventBus`:

- Матч: `OnClientConnected`, `OnClientAuthorized`, `OnClientDisconnected`, `OnRegisterPlayerRequest`, `OnRegisterSpectatorRequest`, `OnCreateBotRequest`, `OnIncomingMatchPacket`, `OnPlayerShouldBeDisconnected`, `OnSandboxCommand`
- Бой: `OnBombDefused`, `OnBombExplosion`, `OnBombPlantingStarted`, `OnContactChanged`, `OnEnemyShieldHit`, `OnGravityZoneEnter`, `OnHit`, `OnHPExpired`, `OnPortalUse`, `OnRevived`, `OnReviveMissed`, `OnUnhooked`, `OnUnitLostControl`, `OnStatsRecalculated`, `OnSyncGroupOwnerChanged`, `OnVisibleByGroupChanged`, `OnWeaponReloadStarted`
- Generic: `OnCreated<T>`, `OnDestroyed<T>`, `OnPresynced<T>`, `OnViewCreated`, `OnViewCreatedSpec<T>`
- UI-surfaced: `OnHighlightedEventComponent`, `OnOverheatMaxEventComponent`, `OnReloadedEventComponent`, `OnResurrectedEventComponent`, `OnResurrectionInterruptedEventComponent`, `OnReviveInterruptedEventComponent`, `OnRevivedEventComponent`
- Lifecycle Apt: `OnAbilityActivePhase`, `OnAptCanceled<Type>`, `OnAptPhaseEnter<Type, Phase>`, `OnAptPhaseExit<Type, Phase>` — все специализации см. в [ctti_types.txt](ctti_types.txt#L164-L223)

### Модель сетевой синхронизации

Каждое сетевое поле инстанциируется через один шаблон:

```
BE::BattleCore::OnComponentFieldSyncedImpl<Component, Container<T>, &Component::field>
```

Где `Container<T>` — это:
- `Timestamped<T, void>` — последнее значение + timestamp
- `DescreteTimeline<T, void[, tick_ms]>` — таймлайн-бакеты (обычно 400 мс)

Всего 188 специализаций — это авторитетный список стейта, который сервер реплицирует клиенту. Полный список: [ctti_types.txt строки 230-418](ctti_types.txt#L230-L418).

> Практический вывод: любое поле, которое **не** в этом списке — либо клиент-локальное (можно безопасно твикать — например, JSON-float конфиги), либо живёт в приватных классах `ClientPacket<...>` ниже (для спуфинга нужен сговор с сервером).

### Client → server пакеты

```
BE::BattleCore::ClientPacket<T>
```

где `T` ∈ `{AbilPacket, AuthPacket, CustomCommandPacket, InputPacket, ShootPacket}` плюс `MovePacket`, `StateSyncPacket`, `SpectatorCommand`. Серверные валидаторы живут в `ShootIntentCheckService` + `BE::CoreTests::ShootIntentValidationTest::*` (11 именованных test-предикатов).

### Enum'ы (`BE::*`)

Runtime string-конвертеры выставляют следующие имена enum'ов, давая полную поверхность значений:

| Enum | Значимые значения |
|------|-------------------|
| `BE::AptType` | `ExtractionRoundCollectSample`, `ExtractionRoundDestroyNest`, `ExtractionRoundEscortTarget`, `ExtractionRoundEvacuation`, `ExtractionRoundKillBoss`, `ExtractionRoundZombie`, `ExtractionZombieSpawn`, `HolyBomb`, `MedicalStation`, `ReviveStation`, `ReviveUnit`, `Shadow`, `Ward`, `Unknown` |
| `BE::AbilityType` / `BE::AbilitySlotName` / `BE::AbilityPhaseName` | Ключи диспетчеризации абилок |
| `BE::AmmoType`, `BE::WeaponType`, `BE::WeaponAttachmentSlotType`, `BE::WeaponStatType`, `BE::WeaponStatCategory`, `BE::ShotType`, `BE::OverheatWeaponState` | Оружие |
| `BE::UnitType`, `BE::UnitClass`, `BE::UnitName`, `BE::UnitBodyType`, `BE::VFXSkin` | Каталог героев / юнитов |
| `BE::BoostName`, `BE::BoostRarity`, `BE::BoostSlot` | Бусты/перки |
| `BE::DroneType`, `BE::DroneModuleType` | Дроны |
| `BE::ZombieType`, `BE::ExtractionObjectiveType`, `BE::ExtractionRoundType`, `BE::CollectableItemType`, `BE::SupplyCrateType` | PvE режимы |
| `BE::BotTemplateId` | Архетип бота |
| `BE::LandCoatingType`, `BE::NavigationAreaType` | Террейн |
| `BE::VisionHideMode`, `BE::VisionRevealMode`, `BattleCore::VisionObstacleGroup`, `BattleCore::GatheredStatus` | **Пайплайн зрения** |
| `BE::TrainCarState`, `BE::TrainCarType` | Поезд-карты |
| `BE::ModeFamily`, `BE::GraphicsQuality`, `BE::HapticSource`, `BE::OperationType`, `BE::MetaTutorialStep`, `BE::MetaWeaponTutorialStep` | Прочее |
| `BE::Trait::{Activation, Area, Target, ValueType}` | Скриптинг трейтов |
| `BE::GameResultPresenter::State` | UI финала матча |
| `BE::NetworkMode`, `BE::NetworkLossMode`, `BE::ConnectionType` | Сеть |

### Протокольные типы

Protobuf-envelope'ы, на которые ECS ссылается by-value:

- `BEMatchProtocol::{BattleStarted, DropStateStarted, DropStateTimer, JoinMatchResponse, PlayLocalBattle}`
- `BEMetaProtocol::{GameResultEvent, GetCurrentMatch_Response, MatchFoundEvent, OkResponse, SearchMatch_Response, StartNewbieGame_Response, StartTeamMatch_Response}`

Полный wire-формат meta/match protobuf см. в [../server-comms.ru.md](../server-comms.ru.md).

### Классы сервисов / «Methods»

C++-singleton'ы, выставляющие публичный API (именование `<Feature>Methods`):

`AbilityMethods`, `AbilitySetupMethods`, `AffectMethods`, `AptMethods`, `ArcMethods`, `BombMethods`, `BotMethods`, `BowMethods`, `BulletStormMethods`, `BumpMethods`, `ChargesMethods`, `ClueMethods`, `CommunicationMethods`, `ConnectionMethods`, `DamageMethods`, `DashMethods`, `DeathCircleMethods`, `DecoyMethods`, `DestinationSelectorMethods`, `DirectorMethods`, `DronePassiveModuleMethods`, `DroneMethods`, `EffectMethods`, `ExplosionMethods`, `ExtractionMethods`, `FireMethods`, `GeometryMethods`, `GrassMethods`, `GravityMethods`, `HearingMethods`, `HeatmapMethods`, `HintMethods`, `HookMethods`, `InfectionMethods`, `ItemMethods`, `LandmineMethods`, `LevelMethods`, `LightningBallMethods`, `MatchMethods`, `MeleeMethods`, `MobilityMethods`, `MoleMethods`, `MovableMethods`, `PiñataMethods`, `PlayerMethods`, `PoisonMethods`, `PortalAbilityMethods`, `PortalMethods`, `PrecalculatedVisibilityMethods`, `PresenterMethods`, `ProjectileMethods`, `PrototypeMethods`, `ResurrectionMethods`, `RevealMethods`, `ReviveMethods`, `SandboxMethods`, `ShieldMethods`, `ShootMethods`, `SoundMethods`, `SprayMethods`, `StateMethods`, `StatsMethods`, `SummonerMethods`, `TalentMethods`, `TeamMethods`, `ThrowingShieldMethods`, `TrainMethods`, `TriggerMethods`, `TurretMethods`, `UnitMethods`, `VisionMethods`, `ZombieMethods`.

Каждый — точка входа для мутации/запроса области фичи. Для целей чита самые релевантные:
- **`VisionMethods`** / **`PrecalculatedVisibilityMethods`** / **`RevealMethods`** — поверхность для воллхака
- **`ShootMethods`** + **`ShootIntentCheckService`** — выстрелы валидируются сервером
- **`HearingMethods`** + **`AudibleEvent`** — что могут слышать враги
- **`GrassMethods`**, **`FireMethods`** — маскировка травой / огненные трейсы (переопределяемы через JSON, см. [../../tweak/json-keys.ru.md](../../tweak/json-keys.ru.md))

### Test-предикаты (серверная валидация)

Строки вида `BE::CoreTests::ShootIntentValidationTest::*` раскрывают одиннадцать проверок целостности выстрела, которые **сервер** прогоняет на каждый `ShootPacket`:

```
lastShotTimeTest           — rate-limit (скорострельность)
numShotsInSeriesTest       — длина очереди
shootIdTest                — монотонный shot ID
shootIntentMaxOutdateTest  — устаревание пакета
shootWithoutTargetTest     — существование цели
shooterLocationFirstShotDelayAgoTest
shooterLocationStopShootingDelayAgoTest
steadyBreakTest            — переход бег/стояние
timeCorrectionTest         — рассинхрон часов клиент-сервер
transformCorrectionTest    — согласованность позиции/поворота
velocityRatioTest          — правдоподобность движения
```

> Они крутятся на сервере. Клиент-онли твики урона/скорострельности будут отклонены.

## Итог — что реально в бинаре

- **5** Obj-C классов, принадлежащих игре (всё остальное — Apple/сторонние: Firebase, Pangle, UnityAds, IronSource, Vungle, Chartboost, Mintegral и т.д.)
- **722** уникальных C++-типа, на которые ссылается `ctti::pretty_function`
- **~600** символов `BE::BattleCore::*` (компоненты, сервисы, методы, события, enum'ы, триггеры)
- **188** специализаций `OnComponentFieldSyncedImpl<...>` — полный список реплицируемых сервером полей
- **8** сервисов фреймворка `ZF3::*`
- **0** символов `GNS::*` (Valve GameNetworkingSockets использует `CMsgSteam*` — уже задокументировано в [../../crypto/keys.ru.md](../../crypto/keys.ru.md))
