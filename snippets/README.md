# Decompiled snippets

*Русская версия: [README.ru.md](README.ru.md).*

Raw Hex-Rays output for the functions referenced throughout the writeup. File per function, keyed by address.

| File | Function |
|---|---|
| [sub_1014C4D90.c](sub_1014C4D90.c) | Swift `RTADebugger`-family `isJailbroken()` |
| [sub_1011FB6D8.c](sub_1011FB6D8.c) | Symlink + presence probe (3 paths) |
| [sub_101204288.c](sub_101204288.c) | Frida/SSH scanner (3 paths) |
| [sub_1012043EC.c](sub_1012043EC.c) | Jailbreak asset scanner (17 paths) |
| [sub_1011FE1E8.c](sub_1011FE1E8.c) | Obj-C method swizzle detector |
| [sub_100FC43A8.c](sub_100FC43A8.c) | Dyld image walker (address → module) |
| [sub_100FC6198.asm](sub_100FC6198.asm) | Mach-O self-parser (disassembly; Hex-Rays failed) |
| [ZFIosHttpDelegate.c](ZFIosHttpDelegate.c) | Main game's `didReceiveChallenge` handler — **not pinned** |
| [CHBAFSecurityPolicy.c](CHBAFSecurityPolicy.c) | Chartboost AFNetworking-style pinning |
| [MTGCustomSecurityPolicy.c](MTGCustomSecurityPolicy.c) | Mintegral DNS-override pinning wrapper |
