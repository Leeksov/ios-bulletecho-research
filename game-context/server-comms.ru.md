# Клиент ↔ сервер

*English: see [server-comms.md](server-comms.md).*

Четыре независимых канала; у каждого свой транспорт, кодирование, auth и профиль безопасности.

## 1. Каналы — обзор

| # | Канал | Транспорт | Кодирование | Pinned? | Auth |
|---|---|---|---|---|---|
| 1 | **Meta** (аккаунт, магазин, клан, matchmaking) | HTTPS POST через `NSURLSession` | Protocol Buffers (`BEMetaProtocol.*`) | ❌ Нет (+ флаг `_ignoreSslErrors`) | `secret_token` |
| 2 | **Match** (in-game PvP) | UDP через Valve GameNetworkingSockets | GNS wire proto | ✔ Ed25519 root CA (зашит) | GNS cert chain + AES-256-GCM |
| 3 | **Voice** | TCP/XMPP + DTLS-SRTP (Vivox) | XMPP станзы | Системный TLS-trust | Vivox токены: user / channel / kick |
| 4 | **WebViews** | HTTPS в WKWebView | HTML/JS | Системный TLS-trust | cookie-based |

## 2. Meta-канал

### 2.1 Транспорт

- Единственный делегат: `-[ZFIosHttpDelegate startRequest:withCallback:policy:threadType:services:timeout:startTime:]` по `0x103748d24`.
  - Принимает готовый `NSURLRequest`, C++-колбэк, `policy` (retry), `threadType`, `shared_ptr<Services>`, timeout, startTime.
  - Использует `NSURLSession sessionWithConfiguration:delegate:delegateQueue:` с `defaultSessionConfiguration` и заданным timeout.
  - Запускает через `dataTaskWithRequest:`. Одноразовый запрос, без reuse на уровне приложения.
- **Пиннинга нет.** `URLSession:task:didReceiveChallenge:completionHandler:` по `0x103749784` доверяет любому серту при выставленном `self->_ignoreSslErrors`, иначе — `NSURLSessionAuthChallengePerformDefaultHandling`. Прокси через Charles с доверенным root-ом ловит весь meta-трафик.
- Body запроса собирается на C++-уровне. Имя хоста, светящееся в телеметрии: **`balancer.be.zeptolab.com`** (зашито в `sub_103244878` по `0x103244f28` как значение поля `game_server` аналитики).

### 2.2 Кодирование — Protocol Buffers

Proto-файлы, запечённые в бинаре (из assertion-путей):

```
classes/server/protobuf/meta_types.pb.cc
classes/server/protobuf/meta_requests.pb.cc
classes/server/protobuf/meta/reward.pb.cc
classes/server/protobuf/meta/ads_spinner.pb.cc
classes/server/protobuf/meta/profile.pb.cc
classes/server/protobuf/meta/parcel.pb.cc
classes/server/protobuf/meta/price.pb.cc
classes/server/protobuf/meta/progress.pb.cc
classes/server/protobuf/meta/event_hub.pb.cc
```

Top-level пакет: `BEMetaProtocol` (Java package: `com.kokokogames.be.protocol.meta`).

### 2.3 RPC-поверхность

Запросы (видно в бинаре):

- **Сессия / identity**: `Login`, `Register`, `RecoveredProfile`, `TransferProfile`, `CancelAccountDeletion`, `CreateAuthenticationLink`, `Heartbeat`.
- **Профиль / каталог**: `GetProfile`, `GetProfilesForTeam`, `GetConfig`, `GetCharContestLeaderboard`, `ResetCharContestCooldown`.
- **Matchmaking**: `SearchMatch`, возвращает enum `SearchMatch.Response.MatchmakingStatus`. Коды ошибок: `MATCHMAKING_MAINTENANCE`, `MATCHMAKING_ERROR`, `MATCHMAKING_SEARCH_COMPLETED`, `MATCHMAKING_SEARCH_TIMEOUT`.
- **Custom lobby**: `Create`, `Join`, `Leave`, `ChangeSettings`, `MarkProfileReady/Unready`, `KickFrom`, `BanFrom`, `SwapTeamMemberToSlot`, `SwapTeamMemberWithSpectator`, `SwapSpectatorWithTeamMember`, `DisableTeamSlot`, `EnableTeamSlot`, `CheckNameIsFree`, `CheckDescription`.
- **Voice**: `GetVivoxTokens` — возвращает `{vivox_user_name, vivox_channel_name, vivox_kick_token}`.
- **Саппорт / админ**: `DebugRequest.GetSecretToken(supportId)`, `AnonDebugRequest.GetSecretToken(supportId)`, `DebugRequest.HackTheGame` (server-gated).
- **Клан**: `KickFromClan`, транзакции piggy-bank и т.д.

Server-push события:

- `ProfileBannedEvent`
- `MatchmakingCanceledEvent`
- `GameResultEvent` с payload'ами `RatingMatchResult` / `CustomLobbyMatchResult` (очки battle-pass, сезон, турнир, клан и т.д.)
- `CustomLobbyEvent.{ProfileJoined, ProfileLeft, ProfileMarkedReady, Unready, Removed, KickedYou, BannedYou, SettingsChanged, TeamMemberSwappedToSlot, TeamMemberSwappedWithSpectator, SpectatorSwappedWithTeamMember, TeamSlotDisabled, TeamSlotEnabled, Recreated, MatchStarted, MatchCanceled, NameChanged, DescriptionChanged}`

### 2.4 Auth

Per-profile `secret_token` эхит в каждом `Login.Request`. Выдаётся сервером в `Register.Response`, `RecoveredProfile`, `TransferProfile.Response`. Нет scope'а, нет expiry, нет refresh'а — утёкший `secret_token` ≈ полный takeover до инвалидации на сервере.

### 2.5 Стейт-машина startup'а клиента — 33 состояния

`sub_102870AD8` по `0x102870AD8` — эмиттер аналитических имён, мапит enum startup-состояния (0..0x20) в строку. Восстановленная последовательность:

```
0  RequestingGameServerUrl       — запрос balancer.be.zeptolab.com, получение URL игрового сервера
1  FirstGameServerRequest        — первый handshake с игровым сервером
2  GameUpdate                    — опциональный апдейт клиента
3  Maintenance                   — обслуживание
4  WaitingUpdate                 — ждём апдейт из стора
5  InternetProblem               — транспортная ошибка
6  ProfileNotFound               — новая установка, профиля нет
7  ProfileBanned                 — перма-бан
8  ProfileBannedTemporarily      — темп-бан
9  GrieferBanned                 — бан за гриф/чит
10 ProfileGdprScheduled          — GDPR grace period
11 ProfileGdprDeleted            — удалён по GDPR
12 FailToLoadConfig              — конфиг не загрузился
13 ProfileBannedTransferred      — профиль перенесён на другое устройство
14 ProfileTransferFailed         — перенос не удался
15 RegistrationApproveRequired   — регистрация через ручное одобрение
16 RequestingConsent             — privacy consent (GDPR / CCPA)
17 RequestingIdfa                — iOS ATT промпт
18 WaitingGoogleConsent          — Funding Choices (UMP)
19 RequestingGoogleConsent       — UMP в процессе
20 LoggingIn                     — Login.Request с secret_token
21 RequestingConfig              — GetConfig (remote config)
22 RequestingProfile             — GetProfile
23 Registering                   — Register.Request (новый профиль)
24 RegistrationCompleted         — OK
25 Registered                    — готов
26 InvalidName                   — сервер отверг никнейм
27 ProfileRestoration            — восстановление по Apple/Google ID
28 ConfigLoaded                  — конфиг OK
29 ProfileLoaded                 — профиль OK
30 RequestingTargetedAd          — фетч сигналов для таргета рекламы
31 Completed                     — готов играть
32 IndiaProfileTransfer          — India-specific transfer (регуляторика)
```

Каждое состояние эмитит string-tagged аналитическое событие — точный client-side timing в бэкенде.

### 2.6 Device-fingerprint на каждом аналитическом событии

`sub_103244878` собирает properties-словарь (~20 полей):

```
app_version             = "7.11.1"           (зашито)
start_version           = "7.11.1" или закеш. first-install версия
device_brand/carrier/manufacturer/model/type/os_version
game_server             = "balancer.be.zeptolab.com"
jailbroken              = bool                (из anti-tamper-сканеров)
notifications_enabled   = bool
is_restored             = bool                (кэш из iCloud)
identifier_for_advertising = IDFA             (если разрешено)
is_target_ads_allowed   = bool                (опц.)
be_device_id            = ZeptoLab per-device ID
google_play_id          = string              (iOS: пусто)
adjust_adid_act         = Adjust active ADID
gpu_id / gpu_max_texture / gpu_setting = "low" | "high"
connection              = wifi | cellular | ethernet
screen_width / screen_height / screen_aspect_ratio
```

### 2.7 Зашитые бэкенд-эндпоинты

| URL | Роль |
|---|---|
| `https://shop.bulletecho.game/` | Внутриигровой шоп в WKWebView |
| `https://client-s3.zeptodev.com/clientside.offers.be` | Блобы оферов/конфига |
| `https://zepto.helpshift.com/hc/faq/1552-my-profile-is-banned` | FAQ для забаненных |
| `https://test.athlos.gg?tenant=zeptolab/bullet_echo` | Athlos test |
| `https://staging-inapp.athlos.gg?tenant=zeptolab/bullet_echo` | Athlos staging webview |

Плюс аналитический label-host `balancer.be.zeptolab.com`.

## 3. Match-канал — детали GNS

Разобран в [README.ru.md §4](README.ru.md#4-мультиплеер--valve-gamenetworkingsockets-gns). Кратко:

- UDP с SDR-rendezvous + ICE для P2P.
- AES-256-GCM + X25519 KX + Ed25519-подписи.
- Корень цепочки сертов: зашитый `ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIJrsoE4XUc5iaNVpACyh4fobLbwm02tOo6AIOtNygpuE ID18220590129359924542`.
- Детект tamper'а пакетов: `"Packet %lld (0x%x) decrypt failed (tampering/spoofing/bug)! mpath%d"` по `0x103f26049`. На ошибку — `k_EResultBanned` / `k_EResultIPBanned`.

In-match enforcement (из log-строк):

- `fail to respawn, banned`
- `node %1 banned after reconnection cooldown %2 seconds`
- `ignore packet frim banned player %1 get nodeId %2`
- `authorized player %3 token %1 node %2`

Тампер на match-уровне — только дисконнект; код `k_EResultBanned`/`k_EResultIPBanned` пробрасывается в meta-слой, где живёт постоянное банное решение через `ProfileBannedEvent`.

## 4. Voice — Vivox

XMPP TCP + DTLS-SRTP. Мост авторизации:

- Клиент зовёт `BEMetaProtocol.GetVivoxTokens` через meta-канал.
- Сервер возвращает `{vivox_user_name, vivox_channel_name, vivox_kick_token}`.
- Клиент поднимает XMPP-сессию с этими токенами; медиа — через DTLS-SRTP.
- Бан: `ParticipantRemovedReasonBanned`, `Banned from the channel`, `resp_channel_get_banned_users`.

## 5. WebViews

Не часть RPC-поверхности, но зовутся через deep-link / in-app:

- **Шоп** — `https://shop.bulletecho.game/`. Cookie-сессия скорее всего приходит из meta (не проверял).
- **Athlos** — offerwall. Test + staging URL-ы едут в релизе (достижимы через dev-переключатель).
- **Helpshift** — только статья про бан.

## 6. Итог по безопасности

| Угроза | Статус |
|---|---|
| MITM meta-трафика | Тривиален: пиннинга нет, есть флаг `_ignoreSslErrors` |
| MITM match-трафика | Очень сложен: AES-256-GCM по UDP, Ed25519-anchored chain |
| Replay auth'а | Возможен при утечке `secret_token` — scope'а/expiry нет |
| Спуф game-server'а | Блокируется GNS chain'ом с зашитым root CA |
| Спуф relay / P2P хоста | Блокируется тем же |
| Спуф meta-сервера | Только ATS / системный trust (если юзер не доверяет rogue CA — не пройдёт) |
