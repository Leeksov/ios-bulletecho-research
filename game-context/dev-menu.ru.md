# Debug / Dev меню

*English: see [dev-menu.md](dev-menu.md).*

**Да — в релизной сборке есть полноценное dev-меню.** Это не мёртвые символы: код UI-билдера, remote-config гейт и серверные RPC — всё разведено. Для реального открытия нужен флаг; вся инфраструктура на месте.

## 1. Исходники (скомпилированы в эту релизную сборку)

Из assert'ов и log-строк:

| .cpp | Что это |
|---|---|
| `PlayDebugScreen.cpp` (`0x103f96bb1`) | In-match debug-оверлей |
| `MetaDebugScreen.*` (`meta_debug_screen_reward`, `MetaDebugScreen_test_pool`) | Debug-экран в меню / лобби |
| `DebugCharacterScreen.cpp` (`0x103f9562b`) | Тестер персонажей (генерит debug-оферы под выбранного героя) |
| `DebugOffersScreen.cpp` (`0x103f99a39`) | Тестер оферов (big/mid/double, рулетки, награды) |

UI-ассет: **`menu/debug_menu.fla`** по `0x1040bcd79` — Adobe Animate (Flash) исходник меню; грузится `sub_103613074`.

## 2. Кнопки `PlayDebugScreen` — `sub_102D1A50C`

Builder-функция in-match debug-панели (большая, `0x15d0` байт). Собирает колонку лейблованных кнопок:

| Лейбл кнопки | Действие |
|---|---|
| **JOIN PLAYTEST MATCHMAKING** / **LEAVE PLAYTEST MATCHMAKING** | Переключает playtest-очередь. Лейбл меняется по проверке `bswap64(*queue_name) == 0x504C415954455354` (ASCII "PLAYTEST"). Идёт в `BEMetaProtocol.DebugRequest.Request.JoinPlaytest`. |
| **SKIP NEWBIE** / **RETURN NEWBIE** | Флипает boolean в `*(config+521)` — скипает newbie-protection в матчмейкинге. |
| **HACK THE GAME** | Вызывает thunk (`ptr_nullsub_4930`); доходит до `BEMetaProtocol.DebugRequest.Request.HackTheGame` на сервере. Server-gated (только саппорт). |
| **current operation: %1** | Live-лейбл с текущим meta-операцией. |
| **(список уровней)** | Кнопка на каждый in-match уровень; список фильтруется, если remote-флаг `play_debug_menu.show_all_level` ≠ `true`. Тап меняет активный уровень. |
| **ALL** | Тоггл "Показать все уровни". |
| **level: none** | Лейбл "уровень не выбран". |
| **PLAY** | Стартует матч на выбранном уровне. |
| **SPECTATOR** | Входит как зритель. |
| **close** | Закрывает панель. |

## 3. MetaDebugScreen — по строкам

- `meta_debug_screen_reward` — UI для выдачи произвольных debug-наград в профиль.
- `MetaDebugScreen_test_pool` — сид test-pool'а в meta.
- `debug_ads_spinner`, `debug_daily_login_bonus`, `debug_offers`, `debug_rewards`, `debug_gacha_config_`, `debug_reward_info_`, `DEBUG_REWARD_INFO`.
- `debug_tournament_progress_popup`, `debug_spend_event_current`, `debug_calendar_product_`, `debug_calendar_product_shop_product_`.
- `debug_no_ads_`, `debug_no_ads_offer_`, `debug_no_ads_inapp`, `debug_no_ads_inapp_fake` — тесты фейкового "no-ads" состояния.
- `debug_character_cards`, `debug_avatar`, `debug_drone`, `debug_disconnect`, `debug_disconnect_button`, `debug_popup`, `debug_void_screen`, `debug_hindi_screen` — разные тестеры экранов.

## 4. `DebugCharacterScreen` / `DebugOffersScreen`

- `debug_offer_big_DebugCharacterScreen`, `debug_offer_mid_DebugCharacterScreen` — генерят "big" и "mid" оферы под выбранного героя.
- `small_DebugOffersScreen_1`..`_4`, `debug_offer_big_DebugOffersScreen_`, `debug_offer_mid_DebugOffersScreen_`, `debug_offer_double_DebugOffersScreen_`, `debug_roulette_DebugOffersScreen` — прототипы экрана оферов под активным тестом.

## 5. Entry-point гейт — не найден

Runtime-гейт, который решает показывать ли DEBUG-entry в UI игры, **не идентифицирован**. Ранее я ошибочно указал Obj-C property `feature_debug_switch`:

```
TB,N,V_feature_debug_switch          @ 0x104203e1d   (property-type encoding)
_feature_debug_switch                @ 0x104223941   (ivar)
feature_debug_switch                 @ 0x10426982d   (selector)
setFeature_debug_switch:             @ 0x1042cff70   (setter)
```

Было неверно. Runtime-проверка (через [tweak/](../tweak/README.ru.md)) показала, что property принадлежит Pangle-SDK-классам **`PAGFeatureCenter`** и **`PAGFeatureDurationModel`** — это внутренний debug-тоггл Pangle-рекламы, не гейт игры. Его флип не открывает `PlayDebugScreen` / `MetaDebugScreen`.

Реальным гейтом правдоподобно может быть:

- Hardcode'нутая проверка build-variant (debug vs. release), вшитая на этапе сборки — тогда в релизе runtime-флага нет, и меню может отсутствовать целиком, если только это не тот же executable, что и internal.
- Staff-маркер в `secret_token` / профиле, возвращаемом `Login.Response` — клиент показывает меню только аккаунтам с серверной меткой.
- Remote-config ключ, имя которого мы ещё не нашли.

В пользу "staff-account" версии: каждая опасная RPC (`HackTheGame`, `JoinPlaytest`, `GetSecretToken`) лежит внутри `BEMetaProtocol.DebugRequest` — наличие `supportId` на `GetSecretToken` — характерная форма staff-auth-модели.

Другие debug-related строки, которые **есть** в бинаре — назначение не подтверждено полностью:

- `play_debug_menu.show_all_level` — config-ключ; читается внутри `sub_102D1A50C` (builder `PlayDebugScreen`). Скорее всего фильтрует список уровней уже открытого меню. Само меню не открывает.
- `debug_mode` / `debug_mode_enabled` / `debug_bot` / `debug_all_bots` / `debug_radiuses` / `debug_element` / `debug_bomb_mismatch` / `debug_tdm_mismatch` — гранулярные тогглы; callers не все разобраны.
- `DEBUG_MENU` по `0x103db65f1` — строковый литерал, ссылок только из data-глобала `0x104809d88`; прямого code-xref не нашлось, поэтому скорее всего это localization-entry, а не runtime-label.
- `DEBUG_PLAY` по `0x103c5f079` — внутри protobuf-descriptor-строки; скорее всего значение enum в debug-playmode схеме meta-протокола.

## 6. Серверные схемы (end-to-end связь не проверена)

Из [server-comms](server-comms.ru.md), protobuf-дескрипторы `BEMetaProtocol` содержат такие debug-RPC шейпы:

- `BEMetaProtocol.DebugRequest.Request.HackTheGame`
- `BEMetaProtocol.DebugRequest.Request.JoinPlaytest`
- `BEMetaProtocol.DebugRequest.Request.GetSecretToken(supportId)` и `AnonDebugRequest.Request.GetSecretToken(supportId)`
- `BEMetaProtocol.DebugRequest.Response.SecretToken{secret_token, uuid}`

Это точно часть схемы, которую клиент бандлит — достаточно для (де)сериализации. Связь между UI-кнопкой **HACK THE GAME** в `sub_102D1A50C` и RPC `DebugRequest.HackTheGame` на сервере — **inferred по именам**, не подтверждена перекрёстной ссылкой в декомпиляции. Callback кнопки (`ptr_nullsub_4930`) ведёт в thunk, который ещё не разбирал.

В любом случае такие действия server-authed. Клиент безусловно может **попытаться** отправить RPC, но примет её сервер.

## 7. Прочие "debug"-крутилки

Не UI-оверлеи, но тогглится:

- `debug_disconnect` / `debug_disconnect_button` — ручной disconnect.
- `debug_garbageBytes` — лог "fail to unpack debug_garbageBytes" (`0x103f6081f`) — намеренный GNS-fuzz пакет, чтобы прогнать decode-путь.
- `debug_notification` — превью нотификации.
- `debug_core_unit` — тест core-unit механики.
- `debug_group`, `debug_price`, `debug_placement` — placement / A-B токены.

## 8. Выводы

- Исходники (`PlayDebugScreen.cpp`, `MetaDebugScreen.*`, `DebugCharacterScreen.cpp`, `DebugOffersScreen.cpp`) и ассет `debug_menu.fla` **скомпилированы в прод-бинарь** — это не мусор. Декомпилированный `sub_102D1A50C` реально строит UI-панель с живыми кнопками.
- **Entry-point гейт, который решает показывать ли DEBUG-entry в главном UI, не идентифицирован.** Ранее я назвал `feature_debug_switch`, но это Pangle-SDK property, не игра.
- Server-authed debug RPC (`HackTheGame`, `JoinPlaytest`, `GetSecretToken`) — схемы в клиенте, принятие на сервере.
- `JoinPlaytest` попадёт в приватную MM-очередь (`PLAYTEST_MATCH_TYPE`) **если** сервер согласится; открытие на клиенте без staff-статуса вероятно даст пустую очередь.
- Строки `HACK THE GAME` и **медаль Hacker** (`MEDAL_HACKER_TITLE`, `menu/profile/medals.psd#hacker`) намекают, что QA прогоняет cheat-путь для регрессионного тестирования — правдоподобная причина, почему инфраструктура остаётся в релизе.

**Что копать дальше, чтобы найти настоящий гейт:**

1. Кто вызывает `sub_102D1A50C` (builder `PlayDebugScreen`) — там и живёт условие entry-point'а.
2. Искать бит `is_staff`, `is_admin` или `role` на `BEMetaProtocol.PublicProfile` или `Login.Response`.
3. Искать код конструкции главного меню, где условно инсертится DEBUG-entry.
