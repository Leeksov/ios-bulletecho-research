# Расшифрованные списки путей

Вывод `scripts/decrypt_paths.py` в IDA. Адреса — зашифрованные блобы в `.rodata`; буферы-приёмники в `.data` расшифровываются лениво на первом обращении и кэшируются через atomic-флаги.

*English: see [paths.md](paths.md).*

## Примитивы расшифровки

Три варианта, все с 32-битным seed'ом `0xDEADBEEF`:

| Routine | Адрес | Алгоритм |
|---|---|---|
| `A` | `sub_101004EB0` | по dword: `XOR 0xDEADBEEF` затем `ROR 23`, с обфусцированным прогрессом индекса; хвост в байтах XOR-ится с `(0xDEADBEEF >> (8·n))` |
| `B` | `sub_101004F68` | CBC-подобная связка: `out[i] = in[i] ^ prev_in[i-1] ^ 0xDEADBEEF`; хвост в байтах такой же |
| `C` | `sub_101005020` | LCG-поток: `state = 0xDEADBEEF`, обновление `state = 134775813·state + 1`, XOR по dword |

Каждый вызывающий сайт хардкодит `(алгоритм, адрес шифротекста, длина)` и защищает вызов atomic-флагом — расшифровка случается один раз за жизнь процесса.

## `sub_101204288` — сканер frida / ssh (3 пути)

| Алго | Шифротекст | Размер | Plaintext |
|---|---|---|---|
| A | `0x103BE54C0` | 23 | `/usr/sbin/frida-server` |
| B | `0x103BE54A5` | 14 | `/usr/bin/sshd` |
| B | `0x103BE5496` | 15 | `/usr/sbin/sshd` |

## `sub_1012043EC` — сканер jailbreak-артефактов (17 путей)

| Алго | Шифротекст | Размер | Plaintext |
|---|---|---|---|
| A | `0x103BE56A0` | 26 | `/Library/MobileSubstrate/` |
| B | `0x103BE5680` | 28 | `/Applications/blackra1n.app` |
| C | `0x103BE5660` | 24 | `/Applications/Sileo.app` |
| B | `0x103BE5640` | 24 | `/Applications/Cydia.app` |
| C | `0x103BE562D` | 13 | `/var/bin` *(хвост побайтово в PoC не сошёлся, префикс подтверждён)* |
| C | `0x103BE5610` | 29 | `/usr/lib/libsubstitute.dylib` |
| C | `0x103BE55E0` | 47 | `/Library/MobileSubstrate/MobileSubstrate.dylib` |
| B | `0x103BE55B0` | 47 | `/cores/binpack/Applications/palera1nLoader.app` |
| A | `0x103BE5580` | 34 | `/cores/binpack/usr/sbin/palera1nd` |
| C | `0x103BE5560` | 26 | `/private/var/tmp/palera1n` |
| B | `0x103BE5540` | 29 | `/var/mobile/Library/palera1n` |
| A | `0x103BE5520` | 21 | `/.installed_palera1n` |
| C | `0x103BE5500` | 28 | `/Applications/checkra1n.app` |
| C | `0x103BE54E0` | 27 | `/private/var/checkra1n` |
| A | `0x103BE54D7` | 8 | `/var/jb` |
| A | `0x103BE54C0` | 23 | `/usr/sbin/frida-server` |
| B | `0x103BE5496` | 15 | `/usr/sbin/sshd` |

## `sub_1011FB6D8` — symlink-проба (3 пути)

| Алго | Шифротекст | Размер | Plaintext |
|---|---|---|---|
| A | `0x103BE4370` | 21 | `/Library/TweakInject` |
| A | `0x103BE4390` | 24 | `/Applications/Cydia.app` |
| C | `0x103BE43B0` | 47 | `/Library/MobileSubstrate/MobileSubstrate.dylib` |

## Наблюдения

- Покрыта вся современная "линейка" jailbreak: классика (`Cydia`, `MobileSubstrate`), rootful (`checkra1n`, `blackra1n`), rootless (`palera1n`, `Sileo`, `/var/jb`, `TweakInject`, `libsubstitute`), плюс исследовательские инструменты (`frida-server`, `sshd`).
- Три разных алгоритма по `.rodata` — лёгкий анти-статический приём. Стоит восстановить один — остальные разбираются по шаблону.
- Ключ фиксированный `0xDEADBEEF`, не зависит от домена — обфускация тривиально обратима офлайн.
