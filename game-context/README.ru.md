# Контекст игры — Bullet Echo (ZeptoLab / KokokoGames)

*English: see [README.md](README.md).*

Бинарник — iOS-сборка **Bullet Echo** (студия KokokoGames внутри ZeptoLab). Многое из остальных разделов становится понятнее с этим контекстом; плюс по пути всплыли интересные факты помимо защиты.

## 1. Идентификация

- Protobuf-namespace: `com.kokokogames.be.protocol.meta` (Java-package-suffix в каждом `BEMetaProtocol.*` сообщении — пример строки по `0x103c3ee0a`). **KokokoGames** — мобильная студия ZeptoLab.
- Build-путь светится в assertion-строках каждой бандленной либы: `/usr/local/opt/buildagent-zeptobuild6_1/work/e7f181b235835312/code/...`. Кастомный Zepto buildagent.
- Support FAQ: `https://zepto.helpshift.com/hc/faq/1552-my-profile-is-banned` (`0x103f8fa1a`).
- Внутриигровой магазин: `https://shop.bulletecho.game/` (`0x103f9d655`).

## 2. Инвентарь бэкенд-эндпоинтов

Прод + стейджинг URL зашиты в бинаре (не подтягиваются удалённо):

| URL | Назначение |
|---|---|
| `https://shop.bulletecho.game/` | Внутриигровой шоп в WKWebView |
| `https://client-s3.zeptodev.com/clientside.offers.be` | Клиент-сайд блобы с оферами/конфигом |
| `https://zepto.helpshift.com/hc/faq/1552-my-profile-is-banned` | Helpshift FAQ для забаненных |
| `https://test.athlos.gg?tenant=zeptolab/bullet_echo` | Athlos test-окружение |
| `https://staging-inapp.athlos.gg?tenant=zeptolab/bullet_echo` | Athlos staging in-app webview |

*Athlos (athlos.gg) — монетизация/offerwall платформа ZeptoLab. Параметр `tenant=zeptolab/bullet_echo` — multi-tenant роутинг.*

Staging-URL в релизной сборке — не находка, а нюанс: ходит туда клиент только при переключателе окружения.

## 3. Модель аутентификации

По сообщениям `BEMetaProtocol.*`, найденным в бинаре:

- Основной auth-примитив — **`secret_token`** на профиль:
  - `Register.Response.secret_token` — выдаётся при первой регистрации.
  - `RecoveredProfile.secret_token` — меняется при восстановлении профиля.
  - `TransferProfile.Response.secret_token` — при переносе на новое устройство.
- **Support/admin-поток** (отдельный набор сообщений, не обычный client-RPC):
  - `DebugRequest.Request.GetSecretToken.supportId` — саппорт запрашивает токен по ID юзера.
  - `DebugRequest.Response.SecretToken.secret_token / uuid` — ответ.
  - `AnonDebugRequest.Request.GetSecretToken.supportId` — то же, анонимный путь.
  - `DebugRequest.Request.HackTheGame` (`0x103c6025b`) — помеченная-для-саппорта команда "hack the game". Клиент носит её descriptor в protobuf'е (чтобы десериализовать ответ), но сам вызов почти наверняка server-gated.
- `Login.Request.secret` — клиент доказывает владение `secret_token` на каждую сессию.
- `CancelAccountDeletion.Request.secret`, `CreateAuthenticationLink.Request.get_secret_of` / `Success.another_secret_token` — потоки восстановления.

Ничего похожего на ротацию/скоуп для этих токенов не видно — украденный `secret_token` = полное взятие аккаунта, пока сервер его не инвалидирует.

## 4. Мультиплеер — Valve GameNetworkingSockets (GNS)

ZeptoLab в игре использует [GameNetworkingSockets](https://github.com/ValveSoftware/GameNetworkingSockets) от Valve для in-match транспорта. Доказательства — полный след debug-путей `/code/libs/GameNetworkingSockets/src/...` и соответствующие protobuf-неймспейсы.

Ключевое:

- **Согласованный шифр**: `k_ESteamNetworkingSocketsCipher_AES_256_GCM` (единственный non-NULL вариант в enum'е).
- **Key exchange**: X25519 / Ed25519 — строки `X25519`, `ED25519`, `KxECDHE`, `kx-ecdhe` по `0x103dbfd08`–`0x103dbfd50`.
- **Cert store**: GNS-ный cert-store (`steamnetworkingsockets_messages_certs.proto`), корневой CA зашит в клиента — см. §5.
- **Протокол**: UDP-based (`steamnetworkingsockets_messages_udp.proto`), сообщения `ChallengeRequest`, `ChallengeReply`, `ConnectRequest`, `ConnectOK`, `ConnectionClosed`, `NoConnection`. P2P через SDR-rendezvous (`CMsgSteamNetworkingP2PRendezvous`) + ICE summary.
- **Identity**: формат `steamid:<u64>` присутствует (`0x103f24342`), но это GNS-инфраструктура — ZeptoLab аутентифицируется через свой `secret_token`, не через Steam.
- Ошибка расшифровки пакета логируется как *"Packet %lld (0x%x) decrypt failed (tampering/spoofing/bug)! mpath%d"* (`0x103f26049`) — детект tamper'а транспортного уровня, триггерит `k_EResultBanned` / `k_EResultIPBanned`.

## 5. Зашитый root CA (мультиплеер)

Встроен прямо в бинаре по `0x103f23c11`:

```
ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIJrsoE4XUc5iaNVpACyh4fobLbwm02tOo6AIOtNygpuE ID18220590129359924542
```

Assertion GNS-cert-store'а по `0x103f23c79` — `V_stristr( STEAMNETWORKINGSOCKETS_HARDCODED_ROOT_CA_KEY, checkID ) != NULL` — подтверждает, что это корневой CA-ключ, которым валидируются идентичности game-server'ов в in-match handshake. Тег `ID18220590129359924542` — ID цепочки сертов ZeptoLab.

**Операционное следствие**: замена root CA в пропатченной сборке даёт возможность имперсонировать match/relay-сервера для того пропатченного клиента, но клиенту всё равно надо сгенерировать валидную AES-256-GCM сессию — cipher suite настоящий, не самописный XOR.

## 6. Voice chat Vivox

Бандлен Unity/Vivox voice SDK. Маркеры:
- C++-неймспейсы `VivoxApi`, `VivoxCore`, `VivoxSystem`.
- XMPP-стек: `VivoxStro::StroConnection` (реализация через strophe).
- DTLS-SRTP для медиа (OpenSSL коды `DTLS_MESSAGE_TOO_BIG`, `BAD_SRTP_MKI_VALUE` и т.д.).

Авторизация Vivox мостится через meta-protocol:
- `BEMetaProtocol.GetVivoxTokens` возвращает `{vivox_user_name, vivox_channel_name, vivox_kick_token}`.
- `VivoxErrorH` — поверхность ошибок, дублирует Vivox-коды.
- `ParticipantRemovedReasonBanned` — voice-ban.

## 7. "wallhack" — это игровая способность, а не чит

Строки, которые сначала выглядят подозрительно (`WallhackTracking`, `impactWallhack`, `HERO_ABILITY_WALLHACK`, `WALLHACK_A_DURATION`, `assets/shaders/wallhackSectors`), — это **in-game hero ability**: в Bullet Echo есть персонаж, который видит сквозь стены ограниченное время. Счётчики "penalty" (`HERO_PENALTY_WALLHACK_SHOT`) — ограничения этой же механики. Телеметрии против wallhack-чита под этими именами нет.

## 8. Модель банов (server-driven)

Все банные решения — со стороны сервера:

| Событие / UI | Где |
|---|---|
| `PROFILE_BANNED`, `ProfileBannedEvent` | meta-protocol event пушится по meta-каналу |
| `ProfileBannedTemporarily`, `ProfileBannedTransferred`, `GrieferBanned` | разновидности банов |
| `BANNED_TITLE`, `PROFILE_TEMP_BANNED`, `custom_lobby_banned_popup`, `LOGIN_BANNED` | ключи локализации для UI |
| `fail to respawn, banned`, `node %1 banned after reconnection cooldown %2 seconds`, `ignore packet frim banned player %1 get nodeId %2` | in-match enforcement (GNS-слой) |
| `req_channel_get_banned_users`, `Banned from the channel` | список банов чат-канала в Vivox |

Клиент не *принимает* решения о бане — только рисует то, что сказал сервер. Бан передаётся по обычному GNS-каналу и наследует защиту AES-256-GCM + X25519 выше.

## 9. Локальное хранение / save

См. [save-storage.ru.md](save-storage.ru.md). Кратко:

- Локальный state: `ZF3::IPreferences` → `NSUserDefaults`. Нет app-layer шифрования.
- Облачная синхронизация: `NSUbiquitousKeyValueStore` для `secret_token` + `uuid` между устройствами под одним Apple ID.
- Источник истины — сервер; локально хранятся только credentials логина + consent + ad-таймеры.
- Исправление: предыдущая заметка про "CRC32 save integrity" относилась к строкам ошибок zstd, а не к save-логике — save-файл не закрыт чексуммой.

## 10. Линкованные, но по факту неиспользуемые фреймворки

- **DeviceCheck.framework** линкован (`/System/Library/Frameworks/DeviceCheck.framework/DeviceCheck`), но **ни одного вызова `DCDevice` / `DCAppAttestService` / `generateAssertion` / `attestKey`**. Ни App Attest, ни DeviceCheck integrity-handshake нет — фреймворк скорее всего подтянул какой-то бандленный ad-SDK (Google), а сама игра его не использует. Упущенная возможность для anti-fraud / anti-cheat на iOS 14+.
- **StoreKit** линкован, `appStoreReceiptURL` / `SKReceiptRefreshRequest` есть для IAP — но server-side receipt-validation в клиентском коде не обнаружено (ожидаемо, валидация — на сервере).

## 11. Сторонние SDK — перекличка

По class-префиксам / бандленным строкам:

| SDK | Роль |
|---|---|
| BidMachine (`BM*`, `BidMachine*`) | Реклама / аукцион |
| Chartboost (`CHB*`) | Реклама |
| Mintegral (`MTG*`) | Реклама, свой SSL-пиннинг (см. [../ssl-pinning/](../ssl-pinning/README.ru.md#3-mintegral)) |
| Pangle / TikTok (`PAG*`, `TikTok*`) | Реклама, streaming CCCryptor-крипта |
| Google Ads / AdMob (`GAD*`) | Реклама, гибрид RSA+AES blob encryption |
| IronSource (`IS*`) | Ads mediation, legacy AES-256-ECB |
| UnityAds (`UnityAds*`) | Реклама, Swift CryptoKit |
| Vungle (`VungleAdsSDK`, `IA*` Fyber/Inneractive) | Реклама, device-info + jailbreak-телеметрия |
| Startapp (`stk_*`, `STK*`) | Реклама |
| Firebase / Google OIDC (`GUL*`, `OID*`, `APM*`) | Аналитика, auth |
| HelpshiftX | Поддержка |
| Vivox | Voice chat |
| ZeptoLab `ZFramework` (`ZF*`) | Внутренний HTTP и платформенная обвязка |
| OpenSSL 3.x | Бандлен для GNS / libssl |

Ни Nakama, ни Playfab, ни Photon — ZeptoLab держит свой бэкенд.

## 12. Инвентарь классов и методов

Полное перечисление всех runtime-типов и Obj-C методов, экспортируемых бинарником, лежит в [classes/](classes/):
- 5 игровых Obj-C классов (93 метода) — iOS platform glue
- 722 уникальных C++-типа через `ctti::pretty_function`
- ~600 символов `BE::BattleCore::*` (компоненты, сервисы, события, enum'ы, триггеры)
- 188 специализаций `OnComponentFieldSyncedImpl<...>` — авторитетный список реплицируемых сервером полей
- 11 предикатов `ShootIntentValidationTest`, раскрывающих серверную валидацию выстрелов

Полный разбор: [classes/README.ru.md](classes/README.ru.md).
