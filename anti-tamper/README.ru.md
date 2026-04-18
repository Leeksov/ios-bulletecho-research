# Anti-tamper / детект jailbreak

В бинарнике присутствуют три независимые "семьи" детектов; каждую использует одна или несколько встроенных ad-SDK, а также сам хост-приложение.

*English: see [README.md](README.md).*

## 1. Swift-проба jailbreak (Vungle `RTADebugger`, сбор device-info)

| Адрес | Функция |
|---|---|
| `0x1014c4570` | `sub_1014C4570` — собирает device-info (версия iOS, имя, RAM, экран, user-interface idiom, `isJailbroken`) |
| `0x1014c4d90` | `sub_1014C4D90` — `isJailbroken()` возвращает `Bool` |

`sub_1014C4D90`:

1. `NSFileManager.fileExistsAtPath:` по пяти зашитым Swift small-string'ам (компактная bit-packed UTF-8 запись):
   - `/Applications/Cydia.app`
   - `/Library/MobileSubstrate/MobileSubstrate.dylib`
   - `/bin/bash`
   - `/usr/sbin/sshd`
   - (+ ещё один короткий путь, вероятно `/bin/sh`)
2. **Проба выхода из песочницы**: пытается `String.write(toFile: "/private/jailbreak.txt", atomically: true, encoding: .utf8)` — если запись *прошла*, значит процесс вне песочницы → устройство с jailbreak. Подчищает через `removeItemAtPath:error:`.
3. Результат кладётся в байт по оффсету 49 в `DeviceInfo`-структуре; отправляется на бэкенд Vungle в поле `isJailBroken` ad-request-пейлоуда (формат-строка по `0x103dfaddd`).

Строки: `0x103ec5480` `"Check if a device is jailbroken"`, `0x103ec5460` `"/private/jailbreak.txt"`.

## 2. Обфусцированные сканеры путей (устойчивы к libc-хукам)

Три разных сканера, все используют единую схему обфускации — см. [obfuscation.ru.md](obfuscation.ru.md).

### 2.1 `sub_1011FB6D8` — symlink + presence

Заточен под rootless-jailbreak. Последовательно проверяет три пути:

| Путь | Что проверяется |
|---|---|
| `/Library/TweakInject` | `stat` → это **симлинк** (`S_IFLNK`, `0xA000`)? Substitute/ElleKit заводят его симлинком в `/var/jb/...`. |
| `/Applications/Cydia.app` | `stat` → существует? |
| `/Library/MobileSubstrate/MobileSubstrate.dylib` | `stat` → `syscall(5, path, 0)` (прямой `open$NOCANCEL`) → `access(path, R_OK)` |

Возвращает `true`, если сработал *любой* путь.

### 2.2 `sub_101204288` — сканер frida + ssh

3 пути, выставляет байт-флаг `byte_104D05CF0`:

- `/usr/sbin/frida-server`
- `/usr/bin/sshd`
- `/usr/sbin/sshd`

На каждом: `stat()` → фоллбек `syscall(188, path, &stat)` (= `stat$NOCANCEL`).

### 2.3 `sub_1012043EC` — сканер jailbreak-артефактов

17 путей, выставляет флаг `byte_104D05CF1`:

```
/Library/MobileSubstrate/
/Applications/blackra1n.app
/Applications/Sileo.app
/Applications/Cydia.app
/var/bin
/usr/lib/libsubstitute.dylib
/Library/MobileSubstrate/MobileSubstrate.dylib
/cores/binpack/Applications/palera1nLoader.app
/cores/binpack/usr/sbin/palera1nd
/private/var/tmp/palera1n
/var/mobile/Library/palera1n
/.installed_palera1n
/Applications/checkra1n.app
/private/var/checkra1n
/var/jb                          ← rootless-bootstrap root
/usr/sbin/frida-server
/usr/sbin/sshd
```

На каждом: `access(path, F_OK)` → фоллбек `syscall(33, path, 0)` (= `access$NOCANCEL`). Любое срабатывание выходит из цикла и поднимает глобальный флаг.

**Зачем пара `access`/`stat` + прямой `syscall`?** iOS-твики типа Liberty Lite, Shadow, A-Bypass перехватывают `access`/`stat`/`fopen` в libc, чтобы возвращать `ENOENT` для чёрного списка. Прямой вызов номера BSD-syscall через `_syscall` обходит эти libc-хуки.

## 3. Детектор Obj-C swizzle / твиков (`sub_1011FE1E8`)

Проходит `class_copyMethodList(cls, &outCount)` для заданного класса. На каждом методе:

1. `dladdr(method_getImplementation(m), &info)`.
2. Если `dli_sname` содержит обфусцированный 11-байтный маркер → флаг (результат = 0, "грязь по sname"). Кандидаты: префикс `_logos_method`/`MSHookIMP`, характерный для MobileSubstrate-твиков.
3. Если `dli_fname` содержит обфусцированный 26-байтный маркер → флаг (результат = 1). Кандидат: `/Library/MobileSubstrate/`.
4. Если `dli_fname` не начинается с пути main-bundle (`[NSBundle mainBundle].bundlePath`) → метод своизжен из внебандловой dylib → флаг.
5. При `a2 != 0` дополнительно разбирает demangled-имя символа `+[Class method]` / `-[Class method]` для кросс-проверки пары "исходный класс ↔ свиззлинг".

Возвращает `NSDictionary *{className: [selectorNames]}`.

**Куда уходит**: в телеметрию ad-SDK как список своизжиных методов рядом с jailbreak-флагом.

## 4. Поток данных / агрегация

- Vungle-SDK шлёт `isJailBroken` (из `sub_1014C4D90`) внутри device-info JSON (`0x103dfaddd`).
- Обфусцированные сканеры (`0x1011FB6D8`, `0x101204288`, `0x1012043EC`) защёлкиваются в `byte_104D05CF0` / `byte_104D05CF1` — читаются в других местах как "устройство с jailbreak".
- Словарь с методами из `sub_1011FE1E8` идёт как список своизжиных селекторов.

**Ни один jailbreak-сигнал не завершает процесс фатально** — всё это телеметрия, решение о фроде принимается на серверной стороне.

## Заметки для обхода (пентест / fuzzing)

- Перезаписать таблицу импорта `_syscall` → нейтрализует фоллбеки (`5`/`33`/`188`), но libc-хуки всё ещё должны покрыть `stat`/`access`.
- Занулить итоговый add-object в `sub_1011FE1E8` → hook-детектор становится бесшумным.
- Swift `sub_1014C4D90` можно вырубить, пробив `x0` в 0 на `0x1014c507c` или `0x1014c51b0`.
