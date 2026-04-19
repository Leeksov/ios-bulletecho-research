# bulletreverse — iOS binary protection analysis

Reverse-engineering notes for the main iOS binary at
`/Users/leeksov/Desktop/bulletreverse/bulletreverse` (analyzed via IDA Pro MCP).

All addresses are the image's preferred load address (ARM64).

*Русская версия: [README.ru.md](README.ru.md).*

## Scope

| Area | Summary |
|---|---|
| [anti-tamper](anti-tamper/) | Jailbreak file scanners, symlink probe, sandbox-write probe, Swift `RTADebugger` device-info payload |
| [anti-debug](anti-debug/) | No `ptrace`/`PT_DENY_ATTACH`, no `sysctl(KERN_PROC_PID)` anti-debug — Fyber `IADebugger` / Vungle `RTADebugger` are SDK telemetry, not anti-debug |
| [dylib-detect](dylib-detect/) | Dyld image walker, Mach-O self-parser, Obj-C method-swizzle detector via `dladdr` |
| [sideload](sideload/) | No real sideload check (`appStoreInsideLoaded` is an IronSource StoreKit overlay feature, not sideload) |
| [crypto](crypto/) | CommonCrypto + Swift CryptoKit inventory; UnityAds `CryptoKitHasher` |
| [ssl-pinning](ssl-pinning/) | AFNetworking-style pinning in Chartboost/Mintegral SDKs; primary game traffic (`ZFIosHttpDelegate`) is **not** pinned |
| [game-context](game-context/) | Game ID (Bullet Echo / KokokoGames), backend endpoints, `secret_token` auth, Valve GameNetworkingSockets, hardcoded root CA, Vivox voice, third-party SDK roll-call |
| &nbsp;&nbsp;↳ [game-context/server-comms](game-context/server-comms.md) | Meta (protobuf over HTTPS), match (GNS UDP), Vivox, WebViews, 33-state client startup machine |
| &nbsp;&nbsp;↳ [game-context/save-storage](game-context/save-storage.md) | Local `ZF3::IPreferences` → NSUserDefaults; iCloud KV sync; **no save-file encryption**, no CRC |
| &nbsp;&nbsp;↳ [game-context/iap](game-context/iap.md) | `ZFStoreKitWorker`: StoreKit 1, base64 receipt to server, `finishTransaction` after server grant |
| &nbsp;&nbsp;↳ [game-context/dev-menu](game-context/dev-menu.md) | Dev-menu C++ sources shipped in release (`PlayDebugScreen`, `MetaDebugScreen`, `DebugCharacterScreen`, `DebugOffersScreen`) with HACK THE GAME / JOIN PLAYTEST buttons; runtime entry-point gate **not identified** (earlier `feature_debug_switch` guess turned out to be a Pangle SDK property) |
| &nbsp;&nbsp;↳ [game-context/classes](game-context/classes/) | Full inventory: 5 ZF* Obj-C classes (93 methods) · 722 C++ types · ~600 `BE::BattleCore::*` symbols · 188 `OnComponentFieldSyncedImpl<...>` specializations · 11 server-side shot-validation predicates |

## Key findings at a glance

1. **Primary HTTPS traffic is not pinned.** `ZFIosHttpDelegate` trusts `serverTrust` when `_ignoreSslErrors` is set, otherwise falls through to NSURLSession default — no cert/public-key pinning. See [ssl-pinning/](ssl-pinning/).
2. **Jailbreak checks are libc-hook-resistant.** Three scanners (`sub_1011FB6D8`, `sub_101204288`, `sub_1012043EC`) use `stat`/`access` first and fall back to direct `syscall(5)` (open), `syscall(33)` (access), `syscall(188)` (stat) so jailbreak evasion tweaks that only hook libc (Liberty Lite, Shadow) are bypassed.
3. **Path lists are obfuscated at rest** (`0xDEADBEEF`-keyed XOR variants) and decrypted lazily into `.data`. Decoded list includes `/Applications/Cydia.app`, `/Applications/Sileo.app`, `/Applications/blackra1n.app`, `/Applications/checkra1n.app`, `/cores/binpack/Applications/palera1nLoader.app`, `/var/jb`, `/Library/TweakInject`, `/Library/MobileSubstrate/`, `/usr/lib/libsubstitute.dylib`, `/usr/sbin/frida-server`, `/usr/sbin/sshd`, etc. See [anti-tamper/paths.md](anti-tamper/paths.md).
4. **Obj-C hook detection is present.** `sub_1011FE1E8` walks `class_copyMethodList`, `dladdr`s each IMP and flags methods whose owning dylib is outside the main bundle path or whose `dli_sname`/`dli_fname` matches hidden tweak markers.
5. **No real anti-debugger.** No `ptrace`, `PT_DENY_ATTACH`, or `sysctl(KERN_PROC)` present. `IADebugger`/`RTADebugger` are ad-SDK debug helpers.
6. **No sideload-specific check.** The `embedded.mobileprovision` literal is unreferenced.

## Layout

```
analysis/
├── README.md           ← you are here
├── anti-tamper/        ← jailbreak / file-presence / swizzle detection
├── anti-debug/         ← debugger-attach checks (none found)
├── dylib-detect/       ← injected-dylib / mach-o walker
├── sideload/           ← App Store / sideload provenance
├── crypto/             ← CommonCrypto + CryptoKit inventory
├── ssl-pinning/        ← per-SDK pinning posture
├── snippets/           ← decompiled C excerpts
└── scripts/            ← IDA Python / decryption helpers
```

## Reproducing the decryption

`scripts/decrypt_paths.py` — mimics `sub_101004EB0`, `sub_101004F68`, `sub_101005020` (XOR + rotate variants keyed on `0xDEADBEEF`). Run inside IDA's Python console after loading the binary. Output in [anti-tamper/paths.md](anti-tamper/paths.md).
