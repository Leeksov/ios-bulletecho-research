# Injected-dylib / Mach-O detection

*Русская версия: [README.ru.md](README.ru.md).*

Three mechanisms:

## 1. `sub_100FC43A8` — resolve address → image

```c
// For a runtime address `a1`, walk dyld-loaded images and return
// (image_name, image_header) if the address falls in one of its __TEXT
// segments. Supports both 32- and 64-bit Mach-O (all four magic values:
// MH_MAGIC_64 / MH_CIGAM_64 / MH_MAGIC / MH_CIGAM).
_dyld_image_count();
for (i=0; i<n; i++) {
    hdr   = _dyld_get_image_header(i);
    slide = _dyld_get_image_vmaddr_slide(i);
    // parse LC_SEGMENT / LC_SEGMENT_64, find segment containing (a1 - slide)
    if (hit) {
        out->name   = _dyld_get_image_name(i);
        out->header = hdr;
        return 1;
    }
}
```

Used by: the crash reporter and the Mach-O self-parser below. Not a standalone check — but the building block that lets the app ask "which dylib owns this pointer?" for every pointer-like value it cares about (function addresses, crash PCs, ObjC IMPs).

## 2. `sub_100FC6198` — Mach-O self/peer parser

Parameters: `(handle, base_address, path)`. Function:

1. Zeros a 0xD8-byte descriptor and stashes the Mach-O base at offset 0.
2. `strdup`s the path into offset `0x10`. *(If path is NULL uses empty string.)*
3. Calls `sub_100FC4A50(base, desc+0x40, 0x1C)` — reads 0x1C bytes of the header.
4. Checks magic against the four Mach-O values (`0xFEEDFACE`, `0xFEEDFACF`, their byte-swapped pairs) and sets an internal "32 vs 64" flag plus a Fat/SwapBytes handler pointer into `desc[0xD0]`.
5. Hex-encodes a 16-byte field (likely the Mach-O UUID) into `desc+0x18` using `"0123456789abcdef"` — a 32-char lowercase hex representation, NUL-terminated at `desc[0x38]`.
6. Reads segment `__TEXT`, computes load-address deltas (ASLR slide check), grabs `__unwind_info`, `__eh_frame`, `__DATA,__crash_info`.
7. Flag byte `byte_104DA39B1` gates two paths:
   - If set → `strstr(path, ".dylib")` check (confirm this is a dylib to scan).
   - Else → a name equality check against `byte_104DA39B1` treated as a C-string (appears to be the main-bundle executable name).

**Interpretation**: a generic Mach-O descriptor builder used by the crash/anti-fraud reporter to snapshot every loaded image. The `__crash_info` read is the giveaway — that's where Apple libraries publish last-exception-message, and crash reporters standardize on slurping it.

String `.dylib` at `0x103e9c23c`. A sibling blob at `0x1048406a8`-`0x104840728` interns `"SubstrateLoader"`, `"MobileSubstrate"`, `"CydiaSubstrate"`, `"libsubstrate"` — candidates the parser's filters compare module-name against.

## 3. `sub_1011FE1E8` — Obj-C method-swizzle detector

Already covered in [../anti-tamper/#3](../anti-tamper/README.md#3-obj-c-method-swizzle--tweak-detection-sub_1011fe1e8). Summarized here for completeness:

1. Iterate `class_copyMethodList(cls, &n)`.
2. For each method, `dladdr(method_getImplementation(m), &info)`.
3. Three rejection tests:
   - `strcasestr(dli_sname, "_logos_method" | similar)` (11-char hidden marker).
   - `strcasestr(dli_fname, "/Library/MobileSubstrate/" | similar)` (26-char hidden marker).
   - IMP dylib path does not begin with `[NSBundle mainBundle].bundlePath` → method was swizzled in from an injected dylib.
4. Cross-checks against demangled symbol `+[Class method]` / `-[Class method]` pattern so it reliably pairs up originator and override.
5. Result: `NSDictionary *{className: [selector]}`, uploaded by the ad SDK as part of fraud-signal telemetry.

## Typical attacker workflow to bypass

- **`sub_1011FE1E8`**: NOP the final `[target addObject:]` or return `nil` early. Cheap.
- **`sub_100FC6198`**: returning 0 short-circuits descriptor use by the crash reporter; no user-visible effect.
- **`sub_100FC43A8`**: not itself a fail-closed predicate, just plumbing — used by others.
