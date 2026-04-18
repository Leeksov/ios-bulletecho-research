# Декомпилированные выжимки

Сырой вывод Hex-Rays для функций, на которые ссылаются остальные разделы. По файлу на функцию, ключ — адрес.

*English: see [README.md](README.md).*

| Файл | Функция |
|---|---|
| [sub_1014C4D90.c](sub_1014C4D90.c) | Swift `RTADebugger`-семейство, `isJailbroken()` |
| [sub_1011FB6D8.c](sub_1011FB6D8.c) | Symlink + presence (3 пути) |
| [sub_101204288.c](sub_101204288.c) | Сканер frida/ssh (3 пути) |
| [sub_1012043EC.c](sub_1012043EC.c) | Сканер jailbreak-артефактов (17 путей) |
| [sub_1011FE1E8.c](sub_1011FE1E8.c) | Детектор Obj-C method swizzle |
| [sub_100FC43A8.c](sub_100FC43A8.c) | dyld image walker (адрес → модуль) |
| [sub_100FC6198.asm](sub_100FC6198.asm) | Mach-O self-parser (дизасм; Hex-Rays сломался) |
| [sub_10078F604.c](sub_10078F604.c) | Google Ads blob encryption (RSA+AES) |
| [ZFIosHttpDelegate.c](ZFIosHttpDelegate.c) | `didReceiveChallenge` основной игры — **не пиннится** |
| [CHBAFSecurityPolicy.c](CHBAFSecurityPolicy.c) | Chartboost AFNetworking-style pinning |
| [MTGCustomSecurityPolicy.c](MTGCustomSecurityPolicy.c) | Mintegral DNS-override обёртка для пиннинга |
