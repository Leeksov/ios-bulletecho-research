# Anti-debugger

**Коротко: её нет.** Ни один кодовый путь в основном бинарнике не делает `ptrace(PT_DENY_ATTACH)`, не читает `kinfo_proc.p_flag & P_TRACED`, не лезет в `task_for_pid` / AMFI-приёмы.

*English: see [README.md](README.md).*

## Доказательства

### Импорты
- `_syscall`, `_sysctl`, `_sysctlbyname` импортируются, но **используются только** для:
  - `sysctl({CTL_KERN, KERN_BOOTTIME}, ...)` — uptime; напр. `-[PAGPrivacy PAGNO_ItNoti]` в `0x1010eacc4` и `sub_100FDB794`.
  - `sysctl({CTL_HW, HW_MEMSIZE}, ...)` — объём RAM.
  - `sysctlbyname("hw.machine")` / lookup модели девайса — во всех встроенных ad-SDK.
- Паттерна `sysctl({CTL_KERN, KERN_PROC, KERN_PROC_PID, getpid()}, ...)` в бинаре нет. MIB-пара `{1, 14}` (0xE00000001) как immediate-константа не встречается.
- `_ptrace` не импортируется. Строк `PT_DENY_ATTACH` / `P_TRACED` / `kinfo_proc` нет.
- Прямые вызовы `_syscall` несут только номера `5` (open), `33` (access), `188` (stat) — см. [../anti-tamper/](../anti-tamper/README.ru.md). Номера `26` (ptrace) там нет.

### Классы "Debugger" — это SDK-хелперы, а не защита

| Символ | Что это на самом деле |
|---|---|
| `IADebugger` (Fyber/Inneractive) | Конфиг-объект — поля `server`, `database`, `mockResponsePath` для in-house ad-testing UI |
| `IADebuggerBuilder` | Builder вышеперечисленного |
| `_TtC12VungleAdsSDK11RTADebugger` | Swift-класс debug-оверлея в Vungle RTA SDK; не триггерится без специальных env-vars (строка `INVOKE_DEBUGGER_WAIT_FOR_ATTACH=0` по адресу `0x103f09aee` — это **Google flag** из встроенного tcmalloc / protobuf, а не runtime-проверка в этом бинаре) |
| `-[IAAdRequest debugger]`, `-[IASDKCore debugger]` | Геттер/сеттер аксессор-селекторы для того же конфига |
| `setCreativeDebugger:`, `showMediationDebugger` | Debug-оверлеи Unity/Mintegral |

Ни один не проверяет состояние процесса.

### `v16@?0@"<IADebuggerBuilder>"8` (0x103dd1017)

Obj-C method-type encoding (`v16@?0@8`): блок `void (IADebuggerBuilder *)`. Чистые метаданные, не runtime-поведение.

## Что *есть* и смежно по теме

- **Crash-reporter (PAG, MTG)** — ходит по `_dyld_image_count` / `_dyld_get_image_header` для аннотации креш-стеков. Не защита; см. [../dylib-detect/](../dylib-detect/README.ru.md).
- **Флаг "игнорить SSL-ошибки"** — `ZFIosHttpDelegate._ignoreSslErrors`, при взведении допускает тривиальный MITM. См. [../ssl-pinning/](../ssl-pinning/README.ru.md).
- **Фоллбеки `syscall(5/33/188)`** — обход libc-хуков для file-existence, а не детект дебаггера.

## Вывод

Отладчики (Frida/lldb/r2) подключаются и работают без сопротивления со стороны бинарника. Усилия защиты сконцентрированы на jailbreak/file-presence и методе-hook детекции, а не на debugger-attach. Это нормально для игр с ads, где SDK'и больше озабочены побегом из sandbox'а (фрод) чем отладкой.
