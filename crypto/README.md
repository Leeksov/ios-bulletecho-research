# Cryptography — where and how it's used

*Русская версия: [README.ru.md](README.ru.md).*

Two subsections:
- [README.md](README.md) — CommonCrypto / CryptoKit usage by call-site (this file).
- [keys.md](keys.md) — **inventory of every hardcoded key and "key-looking" constant** in the binary (start here for secrets).

Two libraries are linked: `libcommonCrypto.dylib` (BSD-style C API) and Swift `CryptoKit`. Primary consumers are the bundled ad SDKs; the game itself uses almost no crypto beyond hashing for cache keys and the HTTP client's non-pinned TLS.

## 1. Inventory by symbol

| API | Callers |
|---|---|
| `CCCrypt` (one-shot AES) | 6 |
| `CCCryptorCreate/Update/Final` (streaming) | 1 Pangle context |
| `CCHmac` (one-shot) | 2 (TikTok, Google) |
| `CCHmacInit/Update/Final` (streaming) | 1 Pangle context |
| `CC_MD5` | 12 — mostly cache-filename hashing |
| `CC_SHA1` | 4 — Firebase/Chartboost/STK |
| `CC_SHA256` | 14 — TikTok, Startapp, AppMeasurement, UnityAds, Google OIDC |
| `CC_SHA512` | generic Swift helpers |
| `SecRandomCopyBytes` | 5 |
| `SecKeyCreateEncryptedData` | 1 (Google Ads blob encryption) |
| Swift `CryptoKit.HashFunction.update/finalize` | ≈ 8 Swift callers |

## 2. Notable call sites

### 2.1 Google Ads "blob encryption" — hybrid RSA+AES — `sub_10078F604`

This is the most structured crypto in the binary. Used to encrypt an ad-request payload before shipping.

```
rand_key[16]  = SecRandomCopyBytes(16)        ← AES key
rand_iv[16]   = SecRandomCopyBytes(16)        ← AES IV
rand_mac[16]  = SecRandomCopyBytes(16)        ← HMAC key

// 1) AES-CBC/ECB-PKCS7 (CCCrypt algorithm=0=kCCAlgorithmAES128, options=1=PKCS7)
ct = CCCrypt(encrypt, AES128, PKCS7, rand_key, 16, rand_iv, plaintext)

// 2) RSA-1024 public-key wrap of rand_key
pub_der      = base64_decode(settings["blob_k"])
pub_hash5    = base64_decode(settings["blob_kb"])         // must be 5 bytes
pub          = SecKeyCreateWithData(pub_der, {kClass:Public, kType:RSA, kSizeInBits:1024})
wrapped_key  = SecKeyCreateEncryptedData(pub, /*alg=*/-1 /*RSAEncryptionRaw?*/, rand_key_blob)

// 3) HMAC (sub_10078FD4C) of [rand_iv | ct] keyed by rand_mac
mac = HMAC(rand_mac, rand_iv | ct)

// 4) output framing
blob = pub_hash5 | wrapped_key | rand_iv | mac | ct
return base64(blob).replaceAll("=", "")
```

Findings:
- Symmetric key is *fresh per call* from `SecRandomCopyBytes` — no key reuse.
- Public key for RSA wrap is **server-controlled** via the GAD settings dictionary (`blob_k`). Rotating the key only requires a config push.
- 5-byte key hash in `blob_kb` is a key-ID for server-side decryption routing.
- The RSA algorithm selector is `(SecKeyAlgorithm)-1` — tells Security.framework to pick the "raw" RSA encryption (no OAEP). This is conservative-weak for one-shot small payloads but still fine for wrapping a 16-byte AES key.

See [snippets/sub_10078F604.c](../snippets/sub_10078F604.c).

### 2.2 IronSource `LPMCrypto` — two-tier AES-256

`-[NSData ISAES256EncryptWithKey:]` (and `-Decrypt`) at `0x100c8f36c` / `0x100c8f544`:

```objc
if ([[[ISMediationServices sharedInstance].provider epServiceProvider] shouldUseLPMCrypto]) {
    // modern path: Swift `IronSource.LPMCrypto.encryptWithData:key:error:`
    return [LPMCrypto encryptWithData:self key:[keyStr dataUsingEncoding:UTF8] error:nil];
}
// legacy path: AES-256 ECB + PKCS7
char  key[33] = {0};  // NUL-terminated 32-byte ASCII
[keyStr getCString:key maxLength:33 encoding:UTF8];
CCCrypt(kCCEncrypt, kCCAlgorithmAES128, kCCOptionPKCS7Padding,  // note: 128 const for AES-all
        key, kCCKeySizeAES256, /*iv=*/NULL,                     // ECB!
        self.bytes, self.length, out, out_cap, &out_len);
```

Findings:
- Legacy path is **AES-256-ECB** (NULL IV + `kCCModeECB` implied when iv is NULL for `CCCrypt`). ECB leaks repetitions — bad for structured payloads.
- Key is derived by **ASCII-to-bytes** (`getCString:encoding:UTF8`), no KDF. Key entropy is whatever the UTF-8 string has.
- New `LPMCrypto` swift class (in `_TtC10IronSource9LPMCrypto`) is the remediated path; gated by a server-side `shouldUseLPMCrypto` flag.

### 2.3 Mintegral MTGBase `os:k:i:` — AES CBC/PKCS7

```objc
+[MTGBase os:plaintext k:key i:iv]  →  CCCrypt(encrypt,
                                               key.length ∈ {16, 24, 32}  ⇒ AES-128/192/256,
                                               PKCS7 padding,
                                               key.bytes, key.length,
                                               iv.bytes /* must be 16 */,
                                               plaintext, ciphertext);
```

Validates all three key lengths; rejects otherwise. No IV randomness check — assumes caller supplies one.

### 2.4 Startapp `-[NSData stk_AESPKCS7PaddingEncryptedDataWithKey:initialVector:]`

Same shape as MTGBase but without key-length validation. Callers in `STK*` classes.

### 2.5 Pangle/PAG streaming crypto — `sub_100FE782C` + `sub_100FE79E8`

Implements a tiny state machine around streaming primitives:

```c
// HMAC init (CCHmacInit)
switch (ctx->hash_id) {      // stored at +392
    case 20: alg = kCCHmacAlgSHA1;   break;
    case 23: alg = kCCHmacAlgSHA256; break;
    default: return ERR;
}
CCHmacInit(ctx, alg, key, keylen);

// Cryptor init (CCCryptorCreate) — direction=decrypt, mode=ECB
CCCryptorCreate(alg=a1, mode=0 /*ECB*/, op=kCCDecrypt, key, keylen, /*iv=*/0, &ctx->cryptor);
```

Mode `0` = `kCCModeECB`. Combined with decrypt-only direction this looks like an ad-creative or asset-decryption pipeline that ships ECB-encrypted blobs keyed server-side and authenticated separately via HMAC (classic encrypt-then-MAC).

### 2.6 TikTok HMAC-SHA256 — `+[TikTokCypher hmacSHA256WithSecret:content:]`

```objc
CCHmac(kCCHmacAlgSHA256,  // = 2
       secret.UTF8String, strlen,
       content.UTF8String, strlen,
       mac);
return [[NSData dataWithBytes:mac length:32] base64EncodedStringWithOptions:0];
```

Standard HMAC; used to sign ad-analytics events.

### 2.7 MD5 for cache keys (not security)

`-[MTGImageCache cachedFileNameForKey:]`, `-[MTGFileCache cachedFileNameForKey:]`, `-[PAGLOTFileCacheImp md5HexDigest:]`, `-[MTGBaseDownloadTask md5Key]`, etc. — straight MD5-hex of URL or file path. Not a cryptographic use; documented here only so it isn't mistaken for one.

### 2.8 Swift CryptoKit hashing

Consumers:
- `UnityAds.CryptoKitHasher` (Swift class) — `SHA256.hash(data:)` for ad-event signing.
- `sub_100F5*` / `sub_100F6*` — ~6 Pangle/PAG-adjacent Swift hashers.
- `sub_1000C*` — UnityAds Swift helpers.

Each site follows the pattern:
```swift
var h = SHA256()
h.update(bufferPointer: UnsafeRawBufferPointer(...))  // Tj witness
let d: SHA256.Digest = h.finalize()
```
(or `SHA384`, `SHA512` — all three digest metadata types are referenced.)

No use of `CryptoKit.SymmetricKey` / `AES.GCM` / `ChaChaPoly.seal` was observed — symmetric encryption is exclusively CommonCrypto in this binary.

## 3. Randomness

`SecRandomCopyBytes` (the proper CSPRNG on iOS) is used by:
- Google Ads blob encryption (`sub_10078F604`) — 48 bytes (key+iv+mac).
- Pangle (`sub_100FE7694`).
- Google OIDC (`+[OIDTokenUtilities randomURLSafeStringWithSize:]`) — PKCE verifier.
- Firebase AppMeasurement (`+[APMNumericUtil randomInt64]`).
- `sub_103426228` — ZFramework internal.

No use of `arc4random` for key material; no evidence of insecure `rand()` keyed derivations.

## 4. Key derivation / storage

No `CCKeyDerivationPBKDF` import — there is **no PBKDF2** in tree. Keys come from:
- `SecRandomCopyBytes` (Google Ads blob).
- Remote config (`GADSettings` `blob_k`, etc.).
- String literals / string fields converted directly via `dataUsingEncoding:` (IronSource legacy) — **weakest link**: if the key material is a string in the binary it's recoverable.
- Keychain access via `Security.framework` — `SecItemCopyMatching` / `SecItemAdd` present but not traced here.

## 5. Bottom line

- **Game-owned crypto**: essentially none; MD5 + SHA256 for cache keys and a non-pinned TLS client.
- **Strongest SDK crypto**: Google Ads blob (hybrid RSA+AES with fresh symmetric keys, server-rotated RSA).
- **Weakest SDK crypto**: IronSource legacy AES-256-ECB with ASCII-string keys — an ECB mode + keys-as-strings combination that leaks structure and is trivially recovered. The new `LPMCrypto` path is gated by a remote flag, so stale installs can still hit the legacy branch.
- **No PBKDF2, no AES-GCM, no authenticated encryption in tree.** Integrity is bolted on via separate HMAC (Google Ads, Pangle).
