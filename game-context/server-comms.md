# Client ↔ server communication

*Русская версия: [server-comms.ru.md](server-comms.ru.md).*

Four independent channels; each has its own transport, encoding, auth, and security posture.

## 1. Channel overview

| # | Channel | Transport | Encoding | Pinned? | Auth |
|---|---|---|---|---|---|
| 1 | **Meta** (account, shop, clan, matchmaking) | HTTPS POST via `NSURLSession` | Protocol Buffers (`BEMetaProtocol.*`) | ❌ No (may flip `_ignoreSslErrors`) | `secret_token` |
| 2 | **Match** (in-game PvP) | UDP via Valve GameNetworkingSockets | GNS wire proto | ✔ Ed25519 root CA anchor (in-binary) | GNS cert chain + AES-256-GCM |
| 3 | **Voice** | TCP/XMPP + DTLS-SRTP (Vivox) | XMPP stanzas | System TLS trust | Vivox user / channel / kick tokens |
| 4 | **WebViews** | HTTPS in WKWebView | HTML/JS | System TLS trust | cookie-based |

## 2. Meta channel

### 2.1 Transport

- Single delegate: `-[ZFIosHttpDelegate startRequest:withCallback:policy:threadType:services:timeout:startTime:]` at `0x103748d24`.
  - Accepts a pre-built `NSURLRequest`, a C++ callback, a `policy` int (retry policy), `threadType`, a `shared_ptr<Services>`, timeout and start-time.
  - Uses `NSURLSession sessionWithConfiguration:delegate:delegateQueue:` with `defaultSessionConfiguration` and the supplied timeout.
  - Resumes via `dataTaskWithRequest:`. Single-shot request, no connection reuse at the app level.
- **No pinning.** `URLSession:task:didReceiveChallenge:completionHandler:` at `0x103749784` trusts any cert when `self->_ignoreSslErrors` is set, otherwise defers to `NSURLSessionAuthChallengePerformDefaultHandling`. Proxying through Charles with a trusted root captures all meta traffic.
- Request body is produced at the C++ level. The hostname used as telemetry label: **`balancer.be.zeptolab.com`** (hardcoded in `sub_103244878` at `0x103244f28` as the value of the analytics `game_server` field).

### 2.2 Encoding — Protocol Buffers

Proto files baked into the binary (assertion paths):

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

Top-level package: `BEMetaProtocol` (Java/Android package: `com.kokokogames.be.protocol.meta`).

### 2.3 RPC surface

Request names (observable in the binary):

- **Session / identity**: `Login`, `Register`, `RecoveredProfile`, `TransferProfile`, `CancelAccountDeletion`, `CreateAuthenticationLink`, `Heartbeat`.
- **Profile / catalog**: `GetProfile`, `GetProfilesForTeam`, `GetConfig` (remote config), `GetCharContestLeaderboard`, `ResetCharContestCooldown`.
- **Matchmaking**: `SearchMatch`, returns `SearchMatch.Response.MatchmakingStatus` enum. Error codes: `MATCHMAKING_MAINTENANCE`, `MATCHMAKING_ERROR`, `MATCHMAKING_SEARCH_COMPLETED`, `MATCHMAKING_SEARCH_TIMEOUT`.
- **Custom lobby**: `CreateCustomLobby`, `JoinCustomLobby`, `LeaveCustomLobby`, `ChangeCustomLobbySettings`, `MarkCustomLobbyProfileReady`, `MarkCustomLobbyProfileUnready`, `KickFromCustomLobby`, `BanFromCustomLobby`, `SwapCustomLobbyTeamMemberToSlot`, `SwapCustomLobbyTeamMemberWithSpectator`, `SwapCustomLobbySpectatorWithTeamMember`, `DisableCustomLobbyTeamSlot`, `EnableCustomLobbyTeamSlot`, `CheckCustomLobbyNameIsFree`, `CheckCustomLobbyDescription`.
- **Voice**: `GetVivoxTokens` — returns `{vivox_user_name, vivox_channel_name, vivox_kick_token}`.
- **Support / admin**: `DebugRequest.GetSecretToken(supportId)`, `AnonDebugRequest.GetSecretToken(supportId)`, `DebugRequest.HackTheGame` (server-gated).
- **Clan**: `KickFromClan`, clan piggy-bank transactions, etc.

Server-pushed events (observable in the binary):

- `ProfileBannedEvent`
- `MatchmakingCanceledEvent`
- `GameResultEvent` with `RatingMatchResult` / `CustomLobbyMatchResult` payloads (battle-pass points, season, tournament, clan, etc.)
- `CustomLobbyEvent.{ProfileJoined, ProfileLeft, ProfileMarkedReady, ProfileMarkedUnready, Removed, KickedYou, BannedYou, SettingsChanged, TeamMemberSwappedToSlot, TeamMemberSwappedWithSpectator, SpectatorSwappedWithTeamMember, TeamSlotDisabled, TeamSlotEnabled, Recreated, MatchStarted, MatchCanceled, NameChanged, DescriptionChanged}`

### 2.4 Auth

Per-profile `secret_token` echoed on every `Login.Request`. Issued by the server in `Register.Response`, `RecoveredProfile`, `TransferProfile.Response`. There is no scope, expiry, or refresh token — a leaked `secret_token` ≈ full account takeover until server invalidates.

### 2.5 Client startup state machine — 33 discrete states

`sub_102870AD8` at `0x102870AD8` is an analytics-name emitter that maps the client bootstrap state enum (0..0x20) to its string name. Reverse-engineered order of operations:

```
0  RequestingGameServerUrl       — hit balancer.be.zeptolab.com, receive game-server URL
1  FirstGameServerRequest        — first handshake with game-server
2  GameUpdate                    — optional client update prompt
3  Maintenance                   — scheduled maintenance window
4  WaitingUpdate                 — waiting on store update
5  InternetProblem               — transport error
6  ProfileNotFound               — new install, no profile exists
7  ProfileBanned                 — permanent ban
8  ProfileBannedTemporarily      — temp ban
9  GrieferBanned                 — grief/cheat ban
10 ProfileGdprScheduled          — profile in GDPR deletion grace period
11 ProfileGdprDeleted            — GDPR-deleted
12 FailToLoadConfig              — config fetch failed
13 ProfileBannedTransferred      — profile moved to another device
14 ProfileTransferFailed         — transfer failed
15 RegistrationApproveRequired   — registration gated by manual approval
16 RequestingConsent             — privacy consent (GDPR / CCPA)
17 RequestingIdfa                — iOS ATT prompt
18 WaitingGoogleConsent          — Funding Choices (UMP)
19 RequestingGoogleConsent       — UMP in progress
20 LoggingIn                     — Login.Request with secret_token
21 RequestingConfig              — GetConfig (remote config)
22 RequestingProfile             — GetProfile
23 Registering                   — Register.Request (new profile flow)
24 RegistrationCompleted         — OK
25 Registered                    — registered ready
26 InvalidName                   — server rejected display name
27 ProfileRestoration            — recovery from external source (Apple/Google ID)
28 ConfigLoaded                  — config OK
29 ProfileLoaded                 — profile OK
30 RequestingTargetedAd          — fetch ad-targeting signals
31 Completed                     — ready to play
32 IndiaProfileTransfer          — India regulatory profile-transfer flow
```

Every state emits a string-tagged analytics event → precise client timing telemetry is available in backend.

### 2.6 Device fingerprint attached to events

`sub_103244878` builds the properties dictionary attached to every analytics event — ≈20 fields:

```
app_version             = "7.11.1"           (hardcoded)
start_version           = "7.11.1" or cached first-install version
device_brand/carrier/manufacturer/model/type/os_version
game_server             = "balancer.be.zeptolab.com"
jailbroken              = bool                (from anti-tamper path scanners)
notifications_enabled   = bool
is_restored             = bool                (cache-restored-from-iCloud)
identifier_for_advertising = IDFA             (if permitted)
is_target_ads_allowed   = bool                (optional)
be_device_id            = ZeptoLab-internal per-device ID
google_play_id          = string              (iOS: empty)
adjust_adid_act         = Adjust active ADID
gpu_id / gpu_max_texture / gpu_setting = "low" | "high"
connection              = wifi | cellular | ethernet
screen_width / screen_height / screen_aspect_ratio
```

### 2.7 Backend endpoints hard-coded

| URL | Role |
|---|---|
| `https://shop.bulletecho.game/` | In-game shop WKWebView |
| `https://client-s3.zeptodev.com/clientside.offers.be` | Offer/config blobs |
| `https://zepto.helpshift.com/hc/faq/1552-my-profile-is-banned` | Helpshift FAQ for banned profiles |
| `https://test.athlos.gg?tenant=zeptolab/bullet_echo` | Athlos test env |
| `https://staging-inapp.athlos.gg?tenant=zeptolab/bullet_echo` | Athlos staging in-app WebView |

Plus the analytics-labelled hostname `balancer.be.zeptolab.com`.

## 3. Match channel — GNS details

Already documented in [README.md §4](README.md#4-multiplayer--valve-gamenetworkingsockets-gns). Summary:

- UDP transport with SDR rendezvous + ICE for P2P.
- AES-256-GCM + X25519 KX + Ed25519 signatures.
- Cert-chain root: in-binary `ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIJrsoE4XUc5iaNVpACyh4fobLbwm02tOo6AIOtNygpuE ID18220590129359924542`.
- Packet tamper detection: `"Packet %lld (0x%x) decrypt failed (tampering/spoofing/bug)! mpath%d"` at `0x103f26049`. On failure: `k_EResultBanned` / `k_EResultIPBanned` propagate to higher layers.

Client-level ban enforcement inside a match (from log strings):

- `fail to respawn, banned`
- `node %1 banned after reconnection cooldown %2 seconds`
- `ignore packet frim banned player %1 get nodeId %2`
- `authorized player %3 token %1 node %2`

Match-level tamper is disconnect-only — the client surfaces the GNS `k_EResultBanned`/`k_EResultIPBanned` code to the meta layer; meta layer subscribes to `ProfileBannedEvent` for permanent ban decisions.

## 4. Voice — Vivox

XMPP TCP + DTLS-SRTP. Auth bridge:

- Client calls `BEMetaProtocol.GetVivoxTokens` via meta channel.
- Server returns `{vivox_user_name, vivox_channel_name, vivox_kick_token}`.
- Client opens XMPP session with those tokens; voice media rides DTLS-SRTP.
- Ban path: `ParticipantRemovedReasonBanned`, `Banned from the channel`, server sends `resp_channel_get_banned_users`.

## 5. WebViews

Not part of the RPC surface but invoked via deep-link/in-app:

- **In-game shop** — `https://shop.bulletecho.game/`. Session cookie from meta? (not verified).
- **Athlos** — offerwall / platform. Test + staging URLs shipped in release (dev toggle reaches them).
- **Helpshift** — ban-help article only.

## 6. Security posture summary

| Concern | Status |
|---|---|
| MITM of meta traffic | Trivial: no pinning, `_ignoreSslErrors` toggle |
| MITM of match traffic | Very hard: AES-256-GCM over UDP, Ed25519-anchored cert chain |
| Auth replay | Possible if `secret_token` leaks — no scope, no expiry |
| Spoofed game-server | Blocked by GNS cert chain with in-binary root CA |
| Spoofed relay / P2P host | Blocked by same |
| Spoofed meta-server | Only blocked by ATS/system trust (unless user trusts a rogue CA) |
