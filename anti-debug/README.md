# Anti-debugger

*Русская версия: [README.ru.md](README.ru.md).*

**Short version: there isn't one.** No code path in the main binary calls `ptrace(PT_DENY_ATTACH)`, reads `kinfo_proc.p_flag & P_TRACED`, or checks `task_for_pid` / `AMFI` outputs.

## Evidence

### Imports
- `_syscall`, `_sysctl`, `_sysctlbyname` are imported but **only** used for:
  - `sysctl({CTL_KERN, KERN_BOOTTIME}, ...)` — uptime; e.g. `-[PAGPrivacy PAGNO_ItNoti]` at `0x1010eacc4` and `sub_100FDB794`.
  - `sysctl({CTL_HW, HW_MEMSIZE}, ...)` — physical RAM.
  - `sysctlbyname("hw.machine")` / device-model lookups across every bundled ad SDK.
- No `sysctl({CTL_KERN, KERN_PROC, KERN_PROC_PID, getpid()}, ...)` pattern anywhere. The MIB pair `{1, 14}` (0xE00000001) does not appear as an immediate in the binary.
- `_ptrace` is not imported. `PT_DENY_ATTACH` / `P_TRACED` / `kinfo_proc` strings are absent.
- `_syscall` direct invocations carry only `5` (open), `33` (access), `188` (stat) immediates — see [../anti-tamper/](../anti-tamper/). Specifically not `26` (ptrace).

### The "Debugger" classes are ad-SDK helpers, not anti-debug

| Symbol | What it actually is |
|---|---|
| `IADebugger` (Fyber/Inneractive) | Configuration object — `server`, `database`, `mockResponsePath` properties for in-house ad testing UI |
| `IADebuggerBuilder` | Builder for the above |
| `_TtC12VungleAdsSDK11RTADebugger` | Swift class for Vungle real-time-ads (RTA) SDK debug overlay; not executed unless `INVOKE_DEBUGGER_WAIT_FOR_ATTACH=0` env var is set (string at `0x103f09aee` is actually a **Google flags** env var from bundled tcmalloc / protobuf, not a runtime check in this binary) |
| `-[IAAdRequest debugger]`, `-[IASDKCore debugger]` | Accessor/mutator selectors for the config object above |
| `setCreativeDebugger:`, `showMediationDebugger` | Unity/Mintegral debug overlays |

None of these query process state.

### `v16@?0@"<IADebuggerBuilder>"8` (0x103dd1017)

Objective-C method-type encoding (`v16@?0@8`) for a block returning `void` with one `IADebuggerBuilder *` argument. Pure metadata. Not runtime behavior.

## What *is* present that is debug-adjacent

- **Crash reporter (PAG, MTG)** — walks `_dyld_image_count` / `_dyld_get_image_header` to annotate crashes. Not a defense; see [../dylib-detect/](../dylib-detect/).
- **SSL-error override flag** — `ZFIosHttpDelegate._ignoreSslErrors` allows trivial MITM when set. See [../ssl-pinning/](../ssl-pinning/).
- **`syscall(5/33/188)` fallbacks** — libc-hook evasion for file-existence checks, not a runtime debugger detector.

## Conclusion

Debuggers (Frida/lldb/r2) attach and operate without resistance at the binary level. All anti-analysis effort is concentrated in jailbreak/file-presence detection and method-hook detection, not debugger-attach detection. This is the norm for games-with-ads where the SDKs care about sandbox escape (fraud) more than debugging.
