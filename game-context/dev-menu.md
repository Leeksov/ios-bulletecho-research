# Debug / Dev menu

*Русская версия: [dev-menu.ru.md](dev-menu.ru.md).*

**Yes — there is a full dev menu in the shipping release binary.** It is not a dead symbol: the UI builder code, the remote-config gate, and the server-side RPCs are all wired up. Triggering it requires a flag; the infrastructure is present.

## 1. Source files (compiled into this release build)

From asserts and log strings:

| .cpp | What |
|---|---|
| `PlayDebugScreen.cpp` (`0x103f96bb1`) | In-match debug overlay |
| `MetaDebugScreen.*` (`meta_debug_screen_reward`, `MetaDebugScreen_test_pool`) | Meta / lobby debug screen |
| `DebugCharacterScreen.cpp` (`0x103f9562b`) | Character tester (spawns debug offers for a chosen hero) |
| `DebugOffersScreen.cpp` (`0x103f99a39`) | Offer tester (big / mid / double offers, roulettes, rewards) |

UI asset: **`menu/debug_menu.fla`** at `0x1040bcd79` — Adobe Animate (Flash) source for the menu; loaded by `sub_103613074`.

## 2. `PlayDebugScreen` controls — `sub_102D1A50C`

The build function of the in-match debug panel (big function, `0x15d0` bytes). It constructs a column of labeled buttons:

| Button label | Action |
|---|---|
| **JOIN PLAYTEST MATCHMAKING** / **LEAVE PLAYTEST MATCHMAKING** | Toggles the playtest queue. Label switches based on `bswap64(*queue_name) == 0x504C415954455354` (ASCII "PLAYTEST"). Wires to `BEMetaProtocol.DebugRequest.Request.JoinPlaytest`. |
| **SKIP NEWBIE** / **RETURN NEWBIE** | Flips a boolean at `*(config+521)` — skips the new-player protection bracket in matchmaking. |
| **HACK THE GAME** | Calls a thunk (`ptr_nullsub_4930`); reaches `BEMetaProtocol.DebugRequest.Request.HackTheGame` on the server. Server-gated (support-only). |
| **current operation: %1** | Live label showing the active meta operation. |
| **(level list)** | Button per in-match level; dynamically filtered unless `play_debug_menu.show_all_level` remote flag is `true`. Tapping swaps the active level. |
| **ALL** | "Show all levels" toggle. |
| **level: none** | Label for no-level state. |
| **PLAY** | Start a match at the chosen level. |
| **SPECTATOR** | Join as spectator. |
| **close** | Dismiss panel. |

## 3. MetaDebugScreen — observed strings

- `meta_debug_screen_reward` — UI for issuing arbitrary debug rewards to the profile.
- `MetaDebugScreen_test_pool` — seeds a test-pool meta state.
- `debug_ads_spinner`, `debug_daily_login_bonus`, `debug_offers`, `debug_rewards`, `debug_gacha_config_`, `debug_reward_info_`, `DEBUG_REWARD_INFO`.
- `debug_tournament_progress_popup`, `debug_spend_event_current`, `debug_calendar_product_`, `debug_calendar_product_shop_product_`.
- `debug_no_ads_`, `debug_no_ads_offer_`, `debug_no_ads_inapp`, `debug_no_ads_inapp_fake` — fake "no-ads" state testing.
- `debug_character_cards`, `debug_avatar`, `debug_drone`, `debug_disconnect`, `debug_disconnect_button`, `debug_popup`, `debug_void_screen`, `debug_hindi_screen` — various screen testers.

## 4. `DebugCharacterScreen` / `DebugOffersScreen`

- `debug_offer_big_DebugCharacterScreen`, `debug_offer_mid_DebugCharacterScreen` — generates "big" and "mid" sized offers targeted to the selected character.
- `small_DebugOffersScreen_1`..`_4`, `debug_offer_big_DebugOffersScreen_`, `debug_offer_mid_DebugOffersScreen_`, `debug_offer_double_DebugOffersScreen_`, `debug_roulette_DebugOffersScreen` — offer screen prototypes under active test.

## 5. Entry-point gate — unknown

The actual runtime gate that decides whether the DEBUG-menu entry-point appears in the game UI is **not identified**. An earlier draft of this doc guessed it was an Obj-C property `feature_debug_switch`:

```
TB,N,V_feature_debug_switch          @ 0x104203e1d   (property type encoding)
_feature_debug_switch                @ 0x104223941   (ivar)
feature_debug_switch                 @ 0x10426982d   (selector)
setFeature_debug_switch:             @ 0x1042cff70   (setter)
```

That was wrong. Runtime checks (via the [tweak/](../tweak/README.md)) confirm this property lives on Pangle SDK classes **`PAGFeatureCenter`** and **`PAGFeatureDurationModel`** — it is Pangle's *internal* ad-SDK debug toggle, not a Bullet Echo gate. Flipping it does not open `PlayDebugScreen` / `MetaDebugScreen`.

The real gate is plausibly one of:

- A hard-coded build-variant check (debug vs. release) compiled in at build time — if so, there is no runtime flag to flip and the menu would be stripped from a proper release unless it's the same executable used internally.
- A staff-account marker on the `secret_token` / profile returned by `Login.Response` — the client shows the menu for specific server-tagged accounts only.
- A `GetConfig` remote-config key whose name we have not yet identified.

Evidence for "server-tagged accounts": every dangerous RPC (`HackTheGame`, `JoinPlaytest`, `GetSecretToken`) is packaged inside `BEMetaProtocol.DebugRequest` — the presence of a `supportId` field on `GetSecretToken` is the usual shape for a staff-auth model.

Other debug-related strings that *do* exist in the binary — uses not fully verified:

- `play_debug_menu.show_all_level` — config key; referenced inside `sub_102D1A50C` (the `PlayDebugScreen` builder). Likely toggles whether the level list is filtered once the menu is already open. Does not by itself open the menu.
- `debug_mode` / `debug_mode_enabled` / `debug_bot` / `debug_all_bots` / `debug_radiuses` / `debug_element` / `debug_bomb_mismatch` / `debug_tdm_mismatch` — granular toggles; callers not fully audited.
- `DEBUG_MENU` at `0x103db65f1` — string literal, only referenced from a data-only global (`0x104809d88`); no direct code xref was found, so this is most likely a localization-table entry rather than a live UI label.
- `DEBUG_PLAY` at `0x103c5f079` — appears inside a protobuf descriptor string; likely a value of an enum in the meta-protocol's debug-playmode schema.

## 6. Server-side plumbing (schemas — not verified end-to-end)

From [server-comms](server-comms.md), the `BEMetaProtocol` protobuf descriptors ship the following debug RPC shapes:

- `BEMetaProtocol.DebugRequest.Request.HackTheGame`
- `BEMetaProtocol.DebugRequest.Request.JoinPlaytest`
- `BEMetaProtocol.DebugRequest.Request.GetSecretToken(supportId)` and `AnonDebugRequest.Request.GetSecretToken(supportId)`
- `BEMetaProtocol.DebugRequest.Response.SecretToken{secret_token, uuid}`

These are definitely part of the schema the client bundles — enough to serialize/deserialize such messages. The link between the **HACK THE GAME** UI button inside `sub_102D1A50C` and the `DebugRequest.HackTheGame` RPC on the server is inferred by name, not confirmed by cross-reference in the decompilation. The button's callback (`ptr_nullsub_4930`) resolves to a thunk not yet analyzed.

Regardless: such actions are server-authed. The client unconditionally can *attempt* to send the RPC, but the server has to accept it.

## 7. Other discovered "debug" knobs

Not UI per se, but toggleable:

- `debug_disconnect` / `debug_disconnect_button` — manual-disconnect testing.
- `debug_garbageBytes` — "fail to unpack debug_garbageBytes" log (`0x103f6081f`) — intentional GNS fuzz packet sent to stress decode path.
- `debug_notification` — notification preview.
- `debug_core_unit` — test for a core-unit mechanic.
- `debug_group`, `debug_price`, `debug_placement` — placement/A-B testing tokens.

## 8. Takeaways

- The source files (`PlayDebugScreen.cpp`, `MetaDebugScreen.*`, `DebugCharacterScreen.cpp`, `DebugOffersScreen.cpp`) and the `debug_menu.fla` asset **are compiled into the production binary** — these are not stripped artifacts. The decompiled `sub_102D1A50C` builds a real UI panel with live buttons.
- **The entry-point gate that decides whether the DEBUG-menu button actually appears on the main UI was not identified.** Candidate earlier guessed (`feature_debug_switch`) is a Pangle-SDK property, not the game's.
- Server-authed debug RPCs (`HackTheGame`, `JoinPlaytest`, `GetSecretToken`) have their schema in the client but acceptance lives on the server.
- The `JoinPlaytest` path would place the player in a private MM queue (`PLAYTEST_MATCH_TYPE`) if the server accepts — opening it client-side should yield an empty queue unless the server treats the caller as staff.
- Strings like `HACK THE GAME` and the **Hacker Medal** (`MEDAL_HACKER_TITLE`, `menu/profile/medals.psd#hacker`) suggest QA exercises the cheat path for regression testing; that is a plausible reason the infrastructure survives into release.

**Follow-ups to identify the real gate:**

1. Find the caller of `sub_102D1A50C` (`PlayDebugScreen` builder) — i.e. *who* constructs the screen. The entry-point's gating condition lives there.
2. Look for a `is_staff`, `is_admin`, or `role`-style bit on `BEMetaProtocol.PublicProfile` or `Login.Response`.
3. Look for main-menu button construction code that conditionally inserts a "DEBUG" item.
