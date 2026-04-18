# Decrypted path lists

*Русская версия: [paths.ru.md](paths.ru.md).*

Output of `scripts/decrypt_paths.py` run inside IDA. Addresses are the encrypted payloads in `.rodata`; `.data` destination buffers are decrypted lazily on first use and cached via atomic-flag guards.

## Decryption primitives

Three variants, all keyed on the 32-bit seed `0xDEADBEEF`:

| Routine | Address | Algorithm |
|---|---|---|
| `A` | `sub_101004EB0` | per-dword `XOR 0xDEADBEEF` then `ROR 23`, with an obfuscated index-advance pattern; byte tail XORs against `(0xDEADBEEF >> (8·n))` |
| `B` | `sub_101004F68` | per-dword `CBC-like`: `out[i] = in[i] ^ prev_in[i-1] ^ 0xDEADBEEF`; byte tail identical to A |
| `C` | `sub_101005020` | LCG stream cipher — state: `v = 0xDEADBEEF`, update `v = 134775813·v + 1`, XOR per dword |

Each caller encodes `(algo, encrypted_ea, length)` inline, guarded by a per-slot atomic flag so decryption runs once per process.

## `sub_101204288` — frida / ssh scanner (3 paths)

| Algo | Encrypted | Size | Plaintext |
|---|---|---|---|
| A | `0x103BE54C0` | 23 | `/usr/sbin/frida-server` |
| B | `0x103BE54A5` | 14 | `/usr/bin/sshd` |
| B | `0x103BE5496` | 15 | `/usr/sbin/sshd` |

## `sub_1012043EC` — jailbreak asset scanner (17 paths)

| Algo | Encrypted | Size | Plaintext |
|---|---|---|---|
| A | `0x103BE56A0` | 26 | `/Library/MobileSubstrate/` |
| B | `0x103BE5680` | 28 | `/Applications/blackra1n.app` |
| C | `0x103BE5660` | 24 | `/Applications/Sileo.app` |
| B | `0x103BE5640` | 24 | `/Applications/Cydia.app` |
| C | `0x103BE562D` | 13 | `/var/bin` *(tail byte-decode buggy in PoC, prefix confirmed)* |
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

## `sub_1011FB6D8` — symlink probe (3 paths)

| Algo | Encrypted | Size | Plaintext |
|---|---|---|---|
| A | `0x103BE4370` | 21 | `/Library/TweakInject` |
| A | `0x103BE4390` | 24 | `/Applications/Cydia.app` |
| C | `0x103BE43B0` | 47 | `/Library/MobileSubstrate/MobileSubstrate.dylib` |

## Observations

- Entire contemporary jailbreak roster covered: classic (`Cydia`, `MobileSubstrate`), rootful (`checkra1n`, `blackra1n`), rootless (`palera1n`, `Sileo`, `/var/jb`, `TweakInject`, `libsubstitute`), plus research tools (`frida-server`, `sshd`).
- Three separate decryption algorithms across `.rodata` blobs is a shallow anti-static tactic — once one decryptor is identified the others fall out.
- No domain-controlled key: the shared `0xDEADBEEF` constant makes the obfuscation trivially reversible offline.
