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

## 5. The gate — `feature_debug_switch`

There is an Obj-C property that toggles the debug surface:

```
TB,N,V_feature_debug_switch          @ 0x104203e1d   (property type encoding)
_feature_debug_switch                @ 0x104223941   (ivar)
feature_debug_switch                 @ 0x10426982d   (selector)
setFeature_debug_switch:             @ 0x1042cff70   (setter)
```

Pattern observed in remote configs is `feature_debug_switch` set to `true|false` — flipping it enables the debug menu entry points in the normal UI. That means the client ships the full debug UI and server decides who sees it.

Additional flags found:

- `play_debug_menu.show_all_level` — if true, `PlayDebugScreen` shows the full level list; otherwise filtered.
- `debug_mode` / `debug_mode_enabled` / `debug_bot` / `debug_all_bots` / `debug_radiuses` / `debug_element` / `debug_bomb_mismatch` / `debug_tdm_mismatch` — granular toggles (mostly consumed by the engine's BE::BattleCore and UI layers).
- `DEBUG_MENU` at `0x103db65f1` — likely the localization key for the main "Debug Menu" entry (string table).
- `DEBUG_PLAY` at `0x103c5f079` — protocol enum value for the play-mode debug flow.

## 6. Server-side plumbing

From [server-comms](server-comms.md):

- `BEMetaProtocol.DebugRequest.Request.HackTheGame` — admin command.
- `BEMetaProtocol.DebugRequest.Request.JoinPlaytest` — playtest queue.
- `BEMetaProtocol.DebugRequest.Request.GetSecretToken(supportId)` and `AnonDebugRequest.Request.GetSecretToken(supportId)` — support-tool flows to retrieve a user's `secret_token`.
- `BEMetaProtocol.DebugRequest.Response.SecretToken{secret_token, uuid}` — the response.
- Ancillary strings: `debug_profile`, `DEBUG_PLAY`.

The client always packs protobuf descriptors for these — necessary to deserialize responses — but the **server is the authority** on who can invoke them. A normal user sending `HackTheGame` presumably gets rejected.

## 7. Other discovered "debug" knobs

Not UI per se, but toggleable:

- `debug_disconnect` / `debug_disconnect_button` — manual-disconnect testing.
- `debug_garbageBytes` — "fail to unpack debug_garbageBytes" log (`0x103f6081f`) — intentional GNS fuzz packet sent to stress decode path.
- `debug_notification` — notification preview.
- `debug_core_unit` — test for a core-unit mechanic.
- `debug_group`, `debug_price`, `debug_placement` — placement/A-B testing tokens.

## 8. Takeaways

- The game **ships a full dev/QA menu** in production builds; it is not a stripped-out build artifact.
- Access is gated by `feature_debug_switch` (remote-config) + server auth. From a security standpoint:
  - If `feature_debug_switch` can be flipped client-side (e.g. via NSUserDefaults manipulation or patching), the menu opens — but the dangerous actions (`HackTheGame`, `JoinPlaytest`, `GetSecretToken`) still go through the server as regular RPCs and will be rejected unless the server trusts the caller.
  - Risk level: **display/QA** actions (level switcher, character tester, offer tester) can be reached locally without server cooperation. **State-mutating** actions require a support-role token on the server.
- The `JoinPlaytest` path is particularly interesting: it places the player in a private MM queue (`PLAYTEST_MATCH_TYPE`) where Q&A staff can run internal matches — if a regular player can enter it, they end up facing other testers only.
- Strings like `HACK THE GAME` and the **Hacker Medal** (`MEDAL_HACKER_TITLE`, `menu/profile/medals.psd#hacker`) suggest QA deliberately exercises the cheat path for regression testing — another reason the infrastructure is retained in release.
