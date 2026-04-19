# Game context — Bullet Echo (ZeptoLab / KokokoGames)

*Русская версия: [README.ru.md](README.ru.md).*

The binary is the iOS build of **Bullet Echo** (ZeptoLab / KokokoGames studio). Many findings in the other sections make more sense once this is established, and several notable non-security-but-relevant facts turn up along the way.

## 1. Identification

- Protobuf namespace: `com.kokokogames.be.protocol.meta` (appears as Java-package suffix inside every `BEMetaProtocol.*` message — example string at `0x103c3ee0a`). **KokokoGames** is ZeptoLab's mobile-games studio.
- Build path leaked in every bundled-library assertion string: `/usr/local/opt/buildagent-zeptobuild6_1/work/e7f181b235835312/code/...`. Confirms a custom Zepto build agent.
- Support FAQ URL: `https://zepto.helpshift.com/hc/faq/1552-my-profile-is-banned` (`0x103f8fa1a`).
- Cloud shop: `https://shop.bulletecho.game/` (`0x103f9d655`).

## 2. Backend / endpoint inventory

Production + staging URLs hardcoded in the binary (not fetched remotely):

| URL | Purpose |
|---|---|
| `https://shop.bulletecho.game/` | In-game shop WKWebView |
| `https://client-s3.zeptodev.com/clientside.offers.be` | Client-side offer/config blobs |
| `https://zepto.helpshift.com/hc/faq/1552-my-profile-is-banned` | Helpshift FAQ for banned profiles |
| `https://test.athlos.gg?tenant=zeptolab/bullet_echo` | Athlos test env |
| `https://staging-inapp.athlos.gg?tenant=zeptolab/bullet_echo` | Athlos staging in-app webview |

*Athlos (athlos.gg) is ZeptoLab's monetization/offer-wall platform. The `tenant=zeptolab/bullet_echo` parameter is multi-tenant routing.*

Staging URLs shipping in a release build is a note, not a finding — they are only reached if the client's environment switch is flipped.

## 3. Authentication model

From the `BEMetaProtocol.*` messages present in-binary:

- Per-profile **`secret_token`** is the auth primitive:
  - `Register.Response.secret_token` — issued at first registration.
  - `RecoveredProfile.secret_token` — replaces the token on profile recovery.
  - `TransferProfile.Response.secret_token` — migrate device → new token.
- **Support/admin flow** (uses a different message set, not the normal client RPC):
  - `DebugRequest.Request.GetSecretToken.supportId` — support staff requests a user's token by support ID.
  - `DebugRequest.Response.SecretToken.secret_token / uuid` — response to above.
  - `AnonDebugRequest.Request.GetSecretToken.supportId` — same, anonymous path.
  - `DebugRequest.Request.HackTheGame` (`0x103c6025b`) — a flagged-for-support "hack the game" command. The client bundles the protobuf descriptor so it *could* deserialize such a response, but the call is almost certainly server-gated.
- `Login.Request.secret` — client proves possession of `secret_token` on each session.
- `CancelAccountDeletion.Request.secret`, `CreateAuthenticationLink.Request.get_secret_of` / `Success.another_secret_token` — recovery flows.

Nothing we saw rotates or scopes these tokens — a stolen `secret_token` yields full account takeover until the server invalidates it.

## 4. Multiplayer — Valve GameNetworkingSockets (GNS)

ZeptoLab ships Valve's [GameNetworkingSockets](https://github.com/ValveSoftware/GameNetworkingSockets) for in-match transport. Evidence is the full debug-string trail of `/code/libs/GameNetworkingSockets/src/...` paths and the matching protobuf namespaces.

Key facts:

- **Negotiated cipher**: `k_ESteamNetworkingSocketsCipher_AES_256_GCM` (the only non-NULL option in the enum).
- **Key exchange**: X25519 / Ed25519 — strings `X25519`, `ED25519`, `KxECDHE`, `kx-ecdhe` at `0x103dbfd08`..`0x103dbfd50`.
- **Certificate store**: GNS-style cert store (`steamnetworkingsockets_messages_certs.proto`) with the root CA hardcoded into the client — see §5.
- **Protocol**: UDP-based (`steamnetworkingsockets_messages_udp.proto`), messages `ChallengeRequest`, `ChallengeReply`, `ConnectRequest`, `ConnectOK`, `ConnectionClosed`, `NoConnection`. P2P path uses SDR rendezvous (`CMsgSteamNetworkingP2PRendezvous`) + ICE summary.
- **Identity**: `steamid:<u64>` format is present (`0x103f24342`), but this is GNS infrastructure — ZeptoLab authenticates via its own `secret_token`, not Steam.
- Packet-decrypt failure is logged as *"Packet %lld (0x%x) decrypt failed (tampering/spoofing/bug)! mpath%d"* (`0x103f26049`) — transport-layer tamper detection, triggers `k_EResultBanned` / `k_EResultIPBanned`.

## 5. Hardcoded root CA (multiplayer)

Embedded directly in the binary at `0x103f23c11`:

```
ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIJrsoE4XUc5iaNVpACyh4fobLbwm02tOo6AIOtNygpuE ID18220590129359924542
```

The GNS certstore assertion at `0x103f23c79` — `V_stristr( STEAMNETWORKINGSOCKETS_HARDCODED_ROOT_CA_KEY, checkID ) != NULL` — confirms this is the top-level CA key used to validate game-server identities during the in-match handshake. The `ID18220590129359924542` tag is the ZeptoLab cert-chain ID.

**Operational implication**: replacing the root CA key in a patched build lets an attacker impersonate match/relay servers to that patched client, but the client must also forge a valid AES-256-GCM session — GNS's cipher suite is genuine, not a homemade XOR.

## 6. Vivox voice chat

Bundled Unity/Vivox voice SDK. Markers:
- C++ namespaces `VivoxApi`, `VivoxCore`, `VivoxSystem`.
- XMPP stack: `VivoxStro::StroConnection` (stroph-based XMPP implementation).
- DTLS-SRTP for media (OpenSSL codes `DTLS_MESSAGE_TOO_BIG`, `BAD_SRTP_MKI_VALUE`, etc.).

Vivox auth is bridged through the meta-protocol:
- `BEMetaProtocol.GetVivoxTokens` returns `{vivox_user_name, vivox_channel_name, vivox_kick_token}`.
- `VivoxErrorH` surface mirrors Vivox's error codes.
- `ParticipantRemovedReasonBanned` — voice-level ban path.

## 7. "wallhack" is a game ability, not a cheat

Strings that look alarming on first read (`WallhackTracking`, `impactWallhack`, `HERO_ABILITY_WALLHACK`, `WALLHACK_A_DURATION`, `assets/shaders/wallhackSectors`) are **in-game hero abilities** — Bullet Echo has a character who can see through walls for a limited duration. Penalty counters (`HERO_PENALTY_WALLHACK_SHOT`) are the same mechanic's restrictions. There is no anti-wallhack telemetry in tree under these names.

## 8. Ban model (server-driven)

All ban decisions come from the server:

| Event / UI | Where |
|---|---|
| `PROFILE_BANNED`, `ProfileBannedEvent` | meta-protocol event pushed over the meta channel |
| `ProfileBannedTemporarily`, `ProfileBannedTransferred`, `GrieferBanned` | ban flavors |
| `BANNED_TITLE`, `PROFILE_TEMP_BANNED`, `custom_lobby_banned_popup`, `LOGIN_BANNED` | localization keys for UI |
| `fail to respawn, banned`, `node %1 banned after reconnection cooldown %2 seconds`, `ignore packet frim banned player %1 get nodeId %2` | in-match enforcement (GNS layer) |
| `req_channel_get_banned_users`, `Banned from the channel` | Vivox channel ban list |

No client-side ban *decision* — the client only renders what the server says. Bans are communicated via the normal GNS session, so they inherit the AES-256-GCM + X25519 protections above.

## 9. Local save / storage

See [save-storage.md](save-storage.md). Short version:

- Local state: `ZF3::IPreferences` → `NSUserDefaults`. No application-layer encryption.
- Cloud sync: `NSUbiquitousKeyValueStore` for `secret_token` + `uuid` across same-Apple-ID devices.
- Authoritative profile lives on the server; local prefs store only login credentials + consent + ad timers.
- Correction: the earlier "CRC32 save integrity" note referred to bundled zstd error strings, not save logic — there is no save-file checksum.

## 10. Linked but apparently unused frameworks

- **DeviceCheck.framework** is linked (`/System/Library/Frameworks/DeviceCheck.framework/DeviceCheck`) but **no `DCDevice` / `DCAppAttestService` / `generateAssertion` / `attestKey` APIs are referenced**. There is no App Attest or DeviceCheck integrity handshake — the framework appears linked by a bundled ad SDK (Google) not by the game. Lost opportunity for anti-fraud / anti-cheat on iOS 14+.
- **StoreKit** is linked and `appStoreReceiptURL` / `SKReceiptRefreshRequest` are present for IAP — but no server receipt-validation call chain was found client-side (it's expected to happen server-side, which is correct).

## 11. Third-party SDK roll-call

Observed by class prefix / bundled strings:

| SDK | Role |
|---|---|
| BidMachine (`BM*`, `BidMachine*`) | Ads / auction |
| Chartboost (`CHB*`) | Ads |
| Mintegral (`MTG*`) | Ads, has own SSL pinning (see [../ssl-pinning/](../ssl-pinning/README.md#3-mintegral)) |
| Pangle / TikTok (`PAG*`, `TikTok*`) | Ads, has streaming CCCryptor crypto |
| Google Ads / AdMob (`GAD*`) | Ads, hybrid RSA+AES blob encryption |
| IronSource (`IS*`) | Ads mediation, legacy AES-256-ECB |
| UnityAds (`UnityAds*`) | Ads, uses Swift CryptoKit |
| Vungle (`VungleAdsSDK`, `IA*` Fyber/Inneractive) | Ads, device-info + jailbreak telemetry |
| Startapp (`stk_*`, `STK*`) | Ads |
| Firebase / Google OIDC (`GUL*`, `OID*`, `APM*`) | Analytics, auth |
| HelpshiftX | Customer support |
| Vivox | Voice chat |
| ZeptoLab `ZFramework` (`ZF*`) | In-house HTTP, platform glue |
| OpenSSL 3.x | Bundled for GNS / `libssl` |

No Nakama / Playfab / Photon — ZeptoLab runs its own backend.

## 12. Class & method inventory

Complete enumeration of every runtime type and Obj-C method exported by the binary lives in [classes/](classes/):
- 5 game-owned Obj-C classes (93 methods) — iOS platform glue
- 722 distinct C++ types via `ctti::pretty_function`
- ~600 `BE::BattleCore::*` symbols (components, services, events, enums, triggers)
- 188 `OnComponentFieldSyncedImpl<...>` specializations — the authoritative list of server-replicated fields
- 11 `ShootIntentValidationTest` predicates revealing server-side shot validation

See [classes/README.md](classes/README.md) for the full breakdown.
