# bulletreverse — анализ защиты iOS-бинарника

Заметки по обратной разработке основного iOS-бинарника из
`/Users/leeksov/Desktop/bulletreverse/bulletreverse` (через IDA Pro MCP).

Все адреса — preferred load address образа (ARM64).

*English: see [README.md](README.md).*

## Разделы

| Область | Краткий вывод |
|---|---|
| [anti-tamper](anti-tamper/README.ru.md) | Сканеры jailbreak-файлов, symlink-пробы, sandbox-write-проба, Swift `RTADebugger` с телеметрией |
| [anti-debug](anti-debug/README.ru.md) | Ни `ptrace`/`PT_DENY_ATTACH`, ни `sysctl(KERN_PROC_PID)` — `IADebugger`/`RTADebugger` это SDK-овые debug-оверлеи, а не защита |
| [dylib-detect](dylib-detect/README.ru.md) | Обходчик dyld-образов, Mach-O self-parser, детектор Obj-C swizzle через `dladdr` |
| [sideload](sideload/README.ru.md) | Реальной проверки sideload нет (`appStoreInsideLoaded` — это оверлей StoreKit от IronSource, а не провенанс) |
| [crypto](crypto/README.ru.md) | Инвентарь CommonCrypto + Swift CryptoKit; UnityAds `CryptoKitHasher` |
| [ssl-pinning](ssl-pinning/README.ru.md) | AFNetworking-style пиннинг в Chartboost/Mintegral; основной трафик игры (`ZFIosHttpDelegate`) **не** пиннится |
| [game-context](game-context/README.ru.md) | Идентификация (Bullet Echo / KokokoGames), бэкенд-эндпоинты, модель `secret_token`, Valve GameNetworkingSockets, зашитый root CA, Vivox voice, сторонние SDK |
| &nbsp;&nbsp;↳ [game-context/server-comms](game-context/server-comms.ru.md) | Meta (protobuf по HTTPS), match (GNS UDP), Vivox, WebViews, 33-состояний startup |
| &nbsp;&nbsp;↳ [game-context/save-storage](game-context/save-storage.ru.md) | Локальный `ZF3::IPreferences` → NSUserDefaults; iCloud KV sync; **шифрования save-файла нет**, CRC тоже нет |
| &nbsp;&nbsp;↳ [game-context/iap](game-context/iap.ru.md) | `ZFStoreKitWorker`: StoreKit 1, чек base64 на сервер, `finishTransaction` после grant'а |
| &nbsp;&nbsp;↳ [game-context/dev-menu](game-context/dev-menu.ru.md) | C++-исходники dev-меню в релизе (`PlayDebugScreen`, `MetaDebugScreen`, `DebugCharacterScreen`, `DebugOffersScreen`) с кнопками HACK THE GAME / JOIN PLAYTEST; runtime entry-point **не идентифицирован** (предыдущая версия ошибочно называла `feature_debug_switch`, который на самом деле Pangle-SDK property) |
| &nbsp;&nbsp;↳ [game-context/classes](game-context/classes/) | Полный инвентарь: 5 игровых Obj-C классов ZF* (93 метода) · 722 C++-типа · ~600 символов `BE::BattleCore::*` · 188 специализаций `OnComponentFieldSyncedImpl<...>` · 11 серверных shot-validation предикатов |

## Главное одним абзацем

1. **Основной HTTPS-трафик не пиннится.** `ZFIosHttpDelegate` безусловно принимает `serverTrust`, если выставлен флаг `_ignoreSslErrors`; иначе отдаёт решение на default NSURLSession — ни cert-pinning, ни pubkey-pinning. Детали в [ssl-pinning/](ssl-pinning/README.ru.md).
2. **Jailbreak-проверки устойчивы к libc-хукам.** Три сканера (`sub_1011FB6D8`, `sub_101204288`, `sub_1012043EC`) сначала пробуют `stat`/`access`, при ошибке фоллбечатся на прямые `syscall(5)` (open), `syscall(33)` (access), `syscall(188)` (stat) — обходят хуки из Liberty Lite / Shadow и им подобных.
3. **Список путей обфусцирован в `.rodata`** (XOR + ROR / LCG-поток на ключе `0xDEADBEEF`) и расшифровывается лениво в `.data`. Расшифровано: `/Applications/Cydia.app`, `/Applications/Sileo.app`, `/Applications/blackra1n.app`, `/Applications/checkra1n.app`, `/cores/binpack/Applications/palera1nLoader.app`, `/var/jb`, `/Library/TweakInject`, `/Library/MobileSubstrate/`, `/usr/lib/libsubstitute.dylib`, `/usr/sbin/frida-server`, `/usr/sbin/sshd`. См. [anti-tamper/paths.ru.md](anti-tamper/paths.ru.md).
4. **Есть детектор Obj-C hook-ов.** `sub_1011FE1E8` проходит `class_copyMethodList`, на каждую IMP делает `dladdr` и помечает методы, чей владеющий dylib не лежит под main-bundle или чей `dli_sname`/`dli_fname` совпадает с обфусцированными маркерами твиков.
5. **Реальной анти-отладки нет.** Нет `ptrace`, `PT_DENY_ATTACH`, `sysctl(KERN_PROC)`. `IADebugger`/`RTADebugger` — config-объекты ad-SDK.
6. **Sideload никак не проверяется.** Строка `embedded.mobileprovision` лежит в `.cstring`, но без xref.

## Структура

```
analysis/
├── README.md           ← англ. версия
├── README.ru.md        ← вы здесь
├── anti-tamper/        ← jailbreak / file-presence / swizzle
├── anti-debug/         ← проверки debugger-attach (не найдены)
├── dylib-detect/       ← детект инжектированных dylib / mach-o walker
├── sideload/           ← App Store / sideload provenance
├── crypto/             ← инвентарь CommonCrypto + CryptoKit
├── ssl-pinning/        ← пиннинг по SDK
├── snippets/           ← декомпилированные C-выжимки
└── scripts/            ← IDA Python / хелперы для расшифровки
```

## Воспроизведение расшифровки путей

`scripts/decrypt_paths.py` — имитирует `sub_101004EB0`, `sub_101004F68`, `sub_101005020` (XOR + rotate варианты, ключ `0xDEADBEEF`). Запускается в Python-консоли IDA после открытия бинарника. Результат — [anti-tamper/paths.ru.md](anti-tamper/paths.ru.md).
