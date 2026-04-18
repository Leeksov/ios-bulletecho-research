# Cryptography inventory

Two crypto stacks are linked. They are used side-by-side; no in-tree hand-rolled crypto was found.

## 1. CommonCrypto (`/usr/lib/system/libcommonCrypto.dylib`)

Heavily used across bundled SDKs. Imported symbols:

- **Hashing**: `CC_SHA1`, `CC_SHA1_Init/Update/Final`, `CC_SHA224`, `CC_SHA256`, `CC_SHA384`, `CC_SHA512` (+ `_Init/Update/Final` flavors), `CC_MD5`.
- **HMAC**: `CCHmac`, `CCHmacInit`, `CCHmacUpdate`, `CCHmacFinal`.
- **Symmetric**: `CCCrypt` (one-shot), `CCCryptorCreate`, `CCCryptorUpdate`, `CCCryptorRelease` (streaming AES/DES).

No `CCKeyDerivationPBKDF` / `CCRandomGenerateBytes` import — key material comes from `SecRandomCopyBytes` elsewhere.

Callers span every bundled ad SDK (Mintegral, Chartboost, Pangle/PAG, UnityAds, IronSource, GoogleAds, BidMachine, Vungle). No single use stands out as security-critical to the game — these are typical SDK-level payload signing / key wrapping.

## 2. Swift CryptoKit (`/System/Library/Frameworks/CryptoKit.framework/CryptoKit`)

Framework linked. Observed protocol witnesses (generic instantiations):

- `_$s9CryptoKit12HashFunctionP6update13bufferPointerySW_tFTj` — `HashFunction.update(bufferPointer:)`
- `_$s9CryptoKit12HashFunctionP8finalize6DigestQzyFTj` — `HashFunction.finalize() -> Digest`
- `_$s9CryptoKit12SHA256DigestVMa` / `SHA384Digest` / `SHA512Digest`
- `_$s9CryptoKit12HashFunctionPxycfCTj` — initializer witness

≈ 87 CryptoKit-related symbol references total.

### Key Swift class: `UnityAds.CryptoKitHasher`

Symbol: `$s8UnityAds15CryptoKitHasherCMa` at `0x1013dc8c4`. Class-metadata accessor — a Swift class named `CryptoKitHasher` inside the `UnityAds` module. Matches UnityAds SDK's hashing utility wrapping `SHA256.hash(data:)` from CryptoKit.

### Other Swift crypto shapes

- `CHBCryptoManagerProtocol` (Chartboost).
- No evidence of `SymmetricKey` / `AES.GCM` / `ChaChaPoly` use — HashFunction only.

## 3. Shared Vungle anti-fraud string `"jailbroken"`

Logged alongside "isJailBroken" field — not a crypto concern per se but relevant to the tamper-detection telemetry story in [../anti-tamper/](../anti-tamper/).

## Observations

- No custom crypto in the primary game binary — all symmetric and hash primitives come from CommonCrypto or CryptoKit. Low risk surface of side-channels in tree code.
- CryptoKit use is confined to **hashing**, not signing or encryption. UnityAds appears to be the heaviest Swift-CryptoKit consumer.
- `SecRandomCopyBytes` is used (`Security.framework` imported) — proper CSPRNG source.
