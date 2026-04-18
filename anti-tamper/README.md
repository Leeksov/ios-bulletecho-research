# Anti-tamper / jailbreak detection

*Русская версия: [README.ru.md](README.ru.md).*

Three independent detection families are present; each is wrapped by one or more ad-SDKs and by the host app.

## 1. Swift jailbreak probe (Vungle `RTADebugger` device info)

| Address | Function |
|---|---|
| `0x1014c4570` | `sub_1014C4570` — collects device info (iOS version, name, RAM, screen, user-interface idiom, `isJailbroken`) |
| `0x1014c4d90` | `sub_1014C4D90` — `isJailbroken()` returns `Bool` |

`sub_1014C4D90`:

1. `NSFileManager.fileExistsAtPath:` on five hard-coded Swift small-strings (inline bit-packed UTF-8):
   - `/Applications/Cydia.app`
   - `/Library/MobileSubstrate/MobileSubstrate.dylib`
   - `/bin/bash`
   - `/usr/sbin/sshd`
   - (+ a shorter path, probably `/bin/sh`)
2. **Sandbox-escape probe**: attempts `String.write(toFile: "/private/jailbreak.txt", atomically: true, encoding: .utf8)` — if the write *succeeds*, the app is running outside the sandbox → jailbroken. Cleans up via `removeItemAtPath:error:`.
3. Result stored in the `_DeviceInfo` struct at byte offset 49; shipped to Vungle backend inside the `isJailBroken` field of the ad-request payload (format string at `0x103dfaddd`).

Strings used: `0x103ec5480` `"Check if a device is jailbroken"`, `0x103ec5460` `"/private/jailbreak.txt"`.

## 2. Obfuscated path scanners (libc-hook-resistant)

The binary has three distinct scanners; all share an obfuscation scheme described in [obfuscation.md](obfuscation.md).

### 2.1 `sub_1011FB6D8` — symlink + presence probe

Rootless-jailbreak oriented. Tests three paths sequentially:

| Path | Test |
|---|---|
| `/Library/TweakInject` | `stat` → is it a **symlink** (`S_IFLNK`, `0xA000`)? Substitute/ElleKit creates this as a symlink to `/var/jb/...`. |
| `/Applications/Cydia.app` | `stat` → exists? |
| `/Library/MobileSubstrate/MobileSubstrate.dylib` | `stat` → `syscall(5, path, 0)` (direct `open$NOCANCEL`) → `access(path, R_OK)` |

Returns `true` if *any* path exists.

### 2.2 `sub_101204288` — frida + ssh scanner

3 paths, set of flag byte `byte_104D05CF0`:

- `/usr/sbin/frida-server`
- `/usr/bin/sshd`
- `/usr/sbin/sshd`

For each: `stat()` → fallback `syscall(188, path, &stat)` (= `stat$NOCANCEL`).

### 2.3 `sub_1012043EC` — jailbreak asset scanner

17 paths, sets flag byte `byte_104D05CF1`:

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
/var/jb                          ← rootless bootstrap root
/usr/sbin/frida-server
/usr/sbin/sshd
```

For each: `access(path, F_OK)` → fallback `syscall(33, path, 0)` (= `access$NOCANCEL`). Any hit short-circuits and sets the global flag.

**Why both `access`/`stat` and direct `syscall`?** iOS jailbreak hiding tweaks (Liberty Lite, Shadow, A-Bypass) hook libc's `access`/`stat`/`fopen` to return `ENOENT` for blacklisted paths. Calling the raw BSD syscall number via `_syscall` bypasses those libc hooks.

## 3. Obj-C method swizzle / tweak detection (`sub_1011FE1E8`)

Walks `class_copyMethodList(cls, &outCount)` for a target class name. For every method:

1. `dladdr(method_getImplementation(m), &info)`.
2. If `dli_sname` contains an obfuscated 11-char marker → flag (result = 0, "bad by sname"). Likely `_logos_method` / `MSHookIMP` / similar tweak-emitted symbol prefix.
3. If `dli_fname` contains an obfuscated 26-char marker → flag (result = 1). Likely `/Library/MobileSubstrate/`.
4. If `dli_fname` doesn't start with the main bundle path (`[NSBundle mainBundle].bundlePath`) → method has been swizzled from a non-bundle dylib → flag.
5. (with `a2 != 0`) parses the demangled selector-name pattern `+[Class method]` / `-[Class method]` to cross-check against the iterated class and method list.

Returns `NSDictionary *{className: [selector names that appear swizzled]}`.

**Usage**: exported into telemetry / anti-fraud payload alongside jailbreak status.

## 4. Data flow / aggregation

- Vungle SDK sends `isJailBroken` flag (from `sub_1014C4D90`) inside device-info JSON (`0x103dfaddd`).
- The obfuscated scanners (`0x1011FB6D8`, `0x101204288`, `0x1012043EC`) latch into `byte_104D05CF0` / `byte_104D05CF1` globals that are consumed elsewhere (likely by the main ad-network fraud gate).
- Obj-C swizzle dict from `sub_1011FE1E8` is reported as a swizzled-method list.

No jailbreak signal fatal-exits the process — all detections are telemetry, surfaced to server-side anti-fraud.

## Bypass notes (for defensive fuzzing / pen-test)

- Patching `_syscall` dispatch at import-stub level neutralizes the fallbacks (`5`/`33`/`188`), but libc hooks must still cover `stat`/`access`.
- Patching `sub_1011FE1E8`'s result aggregation (NULL the dict allocation) silences the hook detector cheaply.
- The Swift `sub_1014C4D90` can be flipped by forcing the return register to 0 at `0x1014c507c` or `0x1014c51b0`.
