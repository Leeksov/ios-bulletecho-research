# Hardcoded keys and key-like constants

*Русская версия: [keys.ru.md](keys.ru.md).*

Every byte sequence in `__cstring` / `__TEXT,__const` that looks like a key was enumerated. This section catalogs what's actually baked into the binary vs. what's a field *name* that happens to contain `key`/`secret`.

## 1. Google Ads "SDK Core" signature public key (RSA-3072)

Location: literal `CFSTR(…)` inside `-[?+ sub_10084E8D4]` at `0x10084ea54`; string at `0x103dae14c`.

```
MIIBigKCAYEAuHy5y67Io0Q+Chw/70xMM6QOWaBk7a1bSoG8dkORs8yrFBKC/6XpJ1nP0XnGt1tv
UBq/nLLLuAtaJN9ONzaxSajaYxr1itHGMBJEtsAlW10CJgyiPYpOjGTyODRtTW9mVN14p3uQ00CL
NLUzsrkKjZwl4Wk14/6bBdQjh/6Em8i1cfQsHeNKQklCtRhVueocIeamakViYlCGLaV+xwKnLSA8
hCF7I36nXb7C0UJGpa1LZmNrwalYYCxq4GfE6LmVkkfwO8fCnD/eKoeonoVXSq483d6e6gZ1W0DZ
6vm/d0v0A7Cv2YkPhjUcq2Xh/mZ6ScAXMs2h/fKRZDkvCBke926aiXBQdwEjLVzmbh7UKcymeqdM
/yo3atkpDhAKyyMLOnAl3C5USo09IN58bRP60DlQo1uTOKWmwlWRraWH7d5SdxpWn5q+Ya+tCmQZ
LjQMPBL7h3tMn2l0P5jncwUDPU2SXubGfnRqrh97+j0WHfZ2Q+S24ybMcqMySzDIfenlAgMBAAE=
```

- DER-decoded: `SEQUENCE { modulus (3072 bits), exponent 0x010001 }`. Classic PKCS#1 `RSAPublicKey`.
- Modulus prefix: `b87cb9cbaec8a3443e0a1c3fef4c4c33a40e59a064edad5b4a81bc764391b3cc…`
- Exponent: 65537 (0x010001).

Usage — `sub_10084E8D4`:

1. Client downloads the AdMob "SDK Core" HTML/JS from a remote URL (response body = `data`).
2. Response carries `x-goog-signature-sdk-1` header (string at `0x103dae40e`) with the signature.
3. Client builds a `SecKey` from the RSA modulus above via `SecKeyCreateWithData({kSecAttrKeyClass: Public, kSecAttrKeyType: RSA, kSecAttrKeySizeInBits: 3072}, …)`.
4. Calls `SecKeyVerifySignature(pub, (SecKeyAlgorithm)-1, data, signature, &err)`. Accepts on success.
5. Parses payload as `"<timestamp_ms>:<html>"`, rejects if `|now − timestamp_ms|` exceeds `sdk_core_signataure_max_age` from `GADSettings`.
6. Loads HTML into `GADJSContext` / `WKWebView` for ad rendering.

Interpretation — **Google's static code-signing public key for AdMob's ad-rendering JS**. Replacing it locally lets a patched client run attacker-signed JS; it does not let an attacker sign payloads that other clients will accept.

## 2. Google Ads GADKit selector-obfuscation key

Location: literal at the call site of `sub_10072F710` — `"7a8f7h58"` (8 bytes, ASCII).

```c
// sub_10072F710 — obfuscated-selector resolver (cached)
SEL sub_10072F710(const char *hex_obfuscated, SEL *cache) {
    if (*cache) return *cache;
    char *plain = sub_100730080("7a8f7h58", 8, hex_obfuscated, strlen(hex_obfuscated), /*mode=*/0);
    SEL s = sel_registerName(plain);
    free(plain);
    *cache = s;
    return s;
}
```

`sub_100730080(mode=0)` dispatches to `sub_100730140 → sub_1007307A8 → sub_100730144` — a small stream cipher keyed by `"7a8f7h58"` that decodes the hex-encoded ciphertexts in the `0x103d9e7ea`..`0x103d9f5d4` cluster.

The decoded strings are **selector and class names** (e.g. `shouldShowConsent:`) — the hex constants are **not** crypto keys, they are obfuscated Obj-C metadata. Cache slots `unk_104CCD2E8`, `unk_104CCD2F0`, `unk_104CCD2F8` etc. hold the decoded SEL/Class pointers after the first call.

Sibling of this scheme — the jailbreak-path scanner obfuscator in [../anti-tamper/obfuscation.md](../anti-tamper/obfuscation.md) using `0xDEADBEEF`. Different SDKs, different primitives.

## 3. ZeptoLab GNS root CA key (already documented)

See [../game-context/#5-hardcoded-root-ca-multiplayer](../game-context/README.md#5-hardcoded-root-ca-multiplayer).

```
ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIJrsoE4XUc5iaNVpACyh4fobLbwm02tOo6AIOtNygpuE ID18220590129359924542
```

Ed25519 public key used by Valve GameNetworkingSockets' certstore as the trust anchor for game-server identities. AES-256-GCM is the only non-NULL negotiated cipher.

## 4. Obfuscation seeds (not crypto keys)

| Seed | Location | Used by |
|---|---|---|
| `0xDEADBEEF` | compile-time constant in 3 decryptors (`sub_101004EB0`, `sub_101004F68`, `sub_101005020`) | jailbreak-path scanners — see [../anti-tamper/obfuscation.md](../anti-tamper/obfuscation.md) |
| `"7a8f7h58"` | literal at call site `0x10072F710` | Google Ads GADKit selector deobfuscator — §2 above |
| `134775813` | compile-time (LCG multiplier from Turbo Pascal/Delphi) | Variant C of the anti-tamper decoders |
| `0x0123456789abcdef` lookup tables | `0x103dc3ce8`, `0x103bc50d1`, `0x103c31fc1`, `0x103d15185` | hex-encoding alphabets / base64 decode scratch; **not secrets** |

## 5. What is *not* in the binary

- **No Firebase API key.** Only format-validation strings (e.g. `API_KEY doesn't match the expected format`). Actual `GOOGLE_APP_ID`, `API_KEY`, and project number come from `GoogleService-Info.plist` in the IPA's bundle resources (not scanned here).
- **No AIza…** Firebase/Google API keys anywhere in `.rodata`.
- **No `sk_live_…` / `sk_test_…` / `rk_…`** Stripe-style keys.
- **No JWT (`eyJ…`)** in the binary.
- **No AppsFlyer Dev Key / Adjust App Token / Amplitude Key.** Strings like `appsflyer_id`, `mvsdk_apiKey`, `amplitude##lightning` are **event field names or config keys**, not their values. Real values come from either `Info.plist` or a remote config fetch.
- **No hardcoded HMAC key.** The Google Ads blob (§2.1 of [README.md](README.md)) uses a fresh per-request HMAC key from `SecRandomCopyBytes`.
- **No static symmetric AES key in the game's own code.** The only long hex constants (`0x103d9e*` cluster) are the GADKit obfuscated-name table — not keys.
- **No embedded TLS cert / PEM certificate chain** other than the RSA-3072 pubkey and the Ed25519 GNS root key discussed above.

## 6. Field names that look like keys

These are labels, not values:

| String | Where | What it is |
|---|---|---|
| `API_KEY`, `GOOGLE_APP_ID`, `FIREBASE_ANALYTICS_CONFIGURATION` | Firebase | plist keys — values read at runtime |
| `mvsdk_apiKey` | Mintegral | dict key in SDK config |
| `appsflyer_id` | ZeptoLab meta-protocol field | field name in `BEMetaProtocol` — value comes from AppsFlyer SDK at runtime |
| `shared_secret`, `secret_token`, `client_secret` | Google OIDC, BEMeta | field names in protobuf/OAuth schemas |
| `publisher_id` | Inneractive/Fyber | config key |
| `X-Goog-Api-Key`, `X-Goog-Signature-SDK-1`, `X-API-KEY`, `Authorization` | HTTP header names | values assembled at runtime |

## 7. Summary

| What | Key? | Note |
|---|---|---|
| Google Ads SDK-Core **RSA-3072 pubkey** | ✔ real asymmetric | Signature anchor — replacing it locally subverts signed JS for *this* client only |
| GNS **Ed25519 root CA** | ✔ real asymmetric | Multiplayer trust anchor |
| GADKit **`"7a8f7h58"`** | ✔ obfuscation key | Used for selector-name hiding, not for security |
| Anti-tamper **`0xDEADBEEF`** seed | ✔ obfuscation seed | Jailbreak-path list obfuscation |
| Everything else marked `_key` / `_secret` | ✘ field names | Values arrive at runtime |

The two real asymmetric keys baked in are both **public keys** (RSA-3072 for Google AdMob SDK Core signature anchor, Ed25519 for ZeptoLab GNS cert store). No long-lived **symmetric** keys, private keys, or bearer tokens are stored in the binary.
