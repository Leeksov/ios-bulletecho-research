"""
Offline/IDA decryptor for the three XOR-0xDEADBEEF string primitives used by
bulletreverse's obfuscated jailbreak-path scanners.

Primitives:
  - variant A: `sub_101004EB0`  (per-dword XOR + ROR 23, obfuscated index)
  - variant B: `sub_101004F68`  (per-dword CBC: XOR prev XOR key)
  - variant C: `sub_101005020`  (per-dword LCG stream: state = 134775813*s + 1)

Run inside IDA's Python console (uses `ida_bytes`) or adapt `u32()` / `byte()`
to read from a pre-dumped binary.
"""
import struct

# === I/O shim =================================================================
try:
    import ida_bytes as _ib
    def u32(ea): return struct.unpack_from("<I", _ib.get_bytes(ea, 4))[0]
    def byte(ea): return _ib.get_byte(ea)
except ImportError:
    # Fallback: read from a flat dump. Edit BIN_PATH + BIN_BASE.
    BIN_PATH = "./bulletreverse"
    BIN_BASE = 0x100000000
    with open(BIN_PATH, "rb") as f:
        _blob = f.read()
    def u32(ea):  return struct.unpack_from("<I", _blob, ea - BIN_BASE)[0]
    def byte(ea): return _blob[ea - BIN_BASE]

# === primitives ===============================================================
KEY = 0xDEADBEEF

def dec_A(ea, n):
    """sub_101004EB0"""
    out = bytearray(n)
    i, v5 = 0, 4
    while v5 <= n:
        d = u32(ea + i) ^ KEY
        r = ((d << 9) | (d >> 23)) & 0xFFFFFFFF
        out[i:i+4] = r.to_bytes(4, "little")
        i, v5 = v5, ((2*v5) & 8) + (v5 ^ 4)
    v3, v7 = i, 0
    while v3 < n:
        out[v3] = byte(ea + v3) ^ ((KEY >> v7) & 0xFF)
        v3 = ((v3 ^ 0xFFFFFFFE) + ((2*v3) | 2) + 1) & 0xFFFFFFFF
        v7 += 8
    return bytes(out)

def dec_B(ea, n):
    """sub_101004F68"""
    out = bytearray(n)
    v4, v5, v6 = 0, 0, 4
    while v6 <= n:
        v7 = u32(ea + v5)
        r = (v4 ^ v7 ^ KEY) & 0xFFFFFFFF
        out[v5:v5+4] = r.to_bytes(4, "little")
        v4 = v7
        old = v6
        v6 = ((v6 ^ 0xFFFFFFFB) + ((2*v6) | 8) + 1) & 0xFFFFFFFF
        v5 = old
    v8 = 0
    while v5 < n:
        out[v5] = byte(ea + v5) ^ ((KEY >> v8) & 0xFF)
        v5 += 1
        v8 += 8
    return bytes(out)

def dec_C(ea, n):
    """sub_101005020"""
    out = bytearray(n)
    state = KEY
    v4, v5 = 0, 0
    while v5 + 8 <= n:
        state = (134775813 * state + 1) & 0xFFFFFFFF
        out[v5:v5+4] = (state ^ u32(ea + v5)).to_bytes(4, "little")
        v4, v5 = v5 + 4, v5 + 4
    v7 = 0
    while v4 < n:
        out[v4] = byte(ea + v4) ^ ((state >> (8 * v7)) & 0xFF)
        v4 = ((v4 ^ 0xFFFFFFFE) + ((2*v4) | 2) + 1) & 0xFFFFFFFF
        v7 += 1
    return bytes(out)

FNS = {"A": dec_A, "B": dec_B, "C": dec_C}

# === call sites ===============================================================
# (caller, variant, encrypted_ea, length) — tuples mirror the inline immediates
# passed by each decryption call-site in the binary.
SUB_101204288 = [
    ("A", 0x103BE54C0, 23),  # /usr/sbin/frida-server
    ("B", 0x103BE54A5, 14),  # /usr/bin/sshd
    ("B", 0x103BE5496, 15),  # /usr/sbin/sshd
]
SUB_1012043EC = [
    ("A", 0x103BE56A0, 26), ("B", 0x103BE5680, 28), ("C", 0x103BE5660, 24),
    ("B", 0x103BE5640, 24), ("C", 0x103BE562D, 13), ("C", 0x103BE5610, 29),
    ("C", 0x103BE55E0, 47), ("B", 0x103BE55B0, 47), ("A", 0x103BE5580, 34),
    ("C", 0x103BE5560, 26), ("B", 0x103BE5540, 29), ("A", 0x103BE5520, 21),
    ("C", 0x103BE5500, 28), ("C", 0x103BE54E0, 27), ("A", 0x103BE54D7,  8),
    ("A", 0x103BE54C0, 23), ("B", 0x103BE5496, 15),
]
SUB_1011FB6D8 = [
    ("A", 0x103BE4370, 21),  # /Library/TweakInject
    ("A", 0x103BE4390, 24),  # /Applications/Cydia.app
    ("C", 0x103BE43B0, 47),  # /Library/MobileSubstrate/MobileSubstrate.dylib
]

if __name__ == "__main__":
    for name, table in [
        ("sub_101204288",  SUB_101204288),
        ("sub_1012043EC",  SUB_1012043EC),
        ("sub_1011FB6D8",  SUB_1011FB6D8),
    ]:
        print(f"=== {name} ===")
        for variant, ea, n in table:
            print(f"  [{variant}] {ea:#x} sz={n:<3} -> {FNS[variant](ea, n)!r}")
