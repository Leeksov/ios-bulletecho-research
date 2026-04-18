# String obfuscation primitives

*Русская версия: [obfuscation.ru.md](obfuscation.ru.md).*

Three string-decryption routines share a one-shot pattern:

```c
// caller pattern
if (!atomic_load(&flag)) {
    decrypt(dst_bss, src_rodata, length);
    atomic_store(1, &flag);
}
// ... use dst_bss ...
```

Keys all derive from a single compile-time constant `0xDEADBEEF`. Running offline is sufficient to recover all plaintexts — see `scripts/decrypt_paths.py`.

## Variant A — `sub_101004EB0`

Per-dword:
```
for i in range(0, n & ~3, step=...):
    d = LE32(src + i) ^ 0xDEADBEEF
    LE32(dst + i) = ror32(d, 23)     # ((d << 9) | (d >> 23)) & 0xFFFFFFFF
```
Index advance is intentionally obfuscated: `v5 = ((2·v5) & 8) + (v5 ^ 4)`, yielding the sequence 4, 8, 12, 8, 12, 8, ... — a cheap anti-disassembly trick. In practice it eventually covers every dword aligned to 4 up to `length`.

Byte tail (`length % 4 != 0`): `dst[v3] = src[v3] ^ ((0xDEADBEEF >> v7) & 0xFF)`, `v7` stepping by 8 each iteration.

## Variant B — `sub_101004F68` (CBC-chained)

```
prev = 0
for i in dwords:
    cur = LE32(src + i)
    LE32(dst + i) = prev ^ cur ^ 0xDEADBEEF
    prev = cur
```

Byte tail identical to A.

## Variant C — `sub_101005020` (LCG stream)

```
state = 0xDEADBEEF
for i in dwords:
    state = (134775813 * state + 1) & 0xFFFFFFFF
    LE32(dst + i) = LE32(src + i) ^ state
```

`134775813` is a well-known Turbo Pascal / Delphi LCG multiplier. Byte tail uses `(state >> (8·k)) & 0xFF`.

## Caller shape

All three are called as `decrypt(dst, src, length)` with:
- `dst` — a `.bss` / `.data` buffer that will hold the plaintext,
- `src` — `.rodata` pointer (in the `0x103B*` / `0x103E*` range in this binary),
- `length` — compile-time immediate.

The `len >= 4` fast path processes 4-byte chunks; the byte tail covers the remainder. Both decryptors leak the exact length because it's an inline immediate to the call — which is what makes recovery trivial.
