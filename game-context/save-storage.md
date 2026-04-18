# Local save / preferences storage

*Русская версия: [save-storage.ru.md](save-storage.ru.md).*

## TL;DR

- **Local state**: `ZF3::IPreferences` abstract service. iOS backing is `NSUserDefaults` (standard plist under `Library/Preferences/<bundleid>.plist`, iOS-encrypted at rest only via Data Protection class C by default). **No application-layer encryption or HMAC seen.**
- **Cloud save**: Apple iCloud key-value store (`NSUbiquitousKeyValueStore`), handler `-[ZFApplicationDelegate onUbiquitousKeyValueStoreDidChangeExternally:]` at `0x10373d78c`.
- **Authoritative state**: lives on the server. `GetProfile` reseeds client state on every launch. Local storage carries `secret_token`, UUID, consent flags, and a handful of ads/watch timers.
- **Integrity**: there is a runtime assertion `cloud->getString(secretKey) == preferences->getString(PrefsKeys::token)` that cross-checks local vs. iCloud `secret_token`. No cryptographic integrity (HMAC/signature) found.
- **No keychain use by the game itself.** Keychain APIs present in the binary belong to Firebase/GTMAppAuth; `secret_token` is **not** keychain-protected.

## Correction vs earlier note

Earlier doc said there was a CRC32 save integrity check. **That was wrong.** The strings `calculate_crc32`, `verify_crc32`, and `"Restored data doesn't match checksum"` come from the bundled **zstd** library, not from the save layer:

- `sub_103438590` (`calculate_crc32`) and `sub_1034385AC` (`verify_crc32`) are unresolved-symbol stubs that `exit(1)` — zstd CRC32 entry points that were stripped from this build.
- `sub_103863AD8` maps zstd error codes to strings (code `22` → *"Restored data doesn't match checksum"*, code `20` → *"Corrupted block detected"*, etc.). This is `ZSTD_getErrorName`.

Save-file integrity is **not** covered by those — they're zstd compression-layer errors. This doc supersedes the earlier statement.

## 1. Preferences service — `ZF3::IPreferences`

C++ service (ZFramework service abstraction). Accessed as `service<ZF3::IPreferences>()`.

Known assertion strings (→ known key names and use):

| Key | Expected invariant | Use |
|---|---|---|
| `PrefsKeys::uuid` | `preferences->getString(PrefsKeys::uuid) == profile->uuid()` | Per-install UUID; matched against the loaded profile's UUID on every launch. If mismatched, the client re-registers / recovers. |
| `PrefsKeys::token` | `cloud->getString(secretKey) == preferences->getString(PrefsKeys::token)` | Per-profile `secret_token` — cached locally so the client can `Login` on cold start without going through re-registration. |
| `PrefsKeys::consent` | `not preferences->hasKey(PrefsKeys::consent) or preferences->getBool(PrefsKeys::consent)` | GDPR / CCPA consent flag. |
| `PrefsKeys::adsPriceWatchStarted` | `preferences->getString(PrefsKeys::adsPriceWatchStarted) == price->id` | Active `watch-ad-for-X` timer; `price->id` correlates the ad view with an offer. |

There is no string-level encryption on the values — assertions compare them as plain UTF-8 strings.

### Backing store on iOS

The only iOS-specific preferences glue in the binary is via `NSUserDefaults` (no bundled SQLite or custom prefs file). Write path: the plist at `Library/Preferences/<bundle>.plist`, which iOS encrypts at rest under the device passcode (Data Protection class C by default — available after first unlock).

**No application-layer encryption**: no `CCCrypt` / `SecKeyCreateEncryptedData` / `CryptoKit.AES.GCM` / `SecItemAdd` calls from ZF* code paths.

## 2. iCloud sync — `NSUbiquitousKeyValueStore`

- Class ref `classRef_NSUbiquitousKeyValueStore` at `0x104ac6370` — used in `-[ZFApplicationDelegate application:didFinishLaunchingWithOptions:]` (`0x10373c928`) and `sub_10377B658`.
- Change notification observer:
  ```objc
  // 0x10373d78c
  -[ZFApplicationDelegate onUbiquitousKeyValueStoreDidChangeExternally:]
  → logs iCloud "Got KeyValueStoreDidChangeExternally event."
  → dispatches the change payload into a ZFramework event bus
    (sub_103725298 + sub_1037249A0 with code dword_104C693B8)
  ```
- **Purpose**: cross-device sync of the profile's `secret_token` + UUID, so a user reinstalling the app on the same Apple ID recovers their account without manual account linking (Sign in with Apple is also present — see `startAppleSignInWithCompletion:` in `ZFViewController`).
- The cloud KV is the reason `cloud->getString(secretKey)` exists in assertions: local value and cloud value must agree or the profile is treated as transferred.

**Encryption**: iCloud Key-Value Store values are TLS-transported and Apple-managed at rest. No application-layer encryption is applied before writing.

## 3. What actually matters for cheating

Because **all** profile state (inventory, currency, stats, matches) lives on the server and is rehydrated via `GetProfile`, **editing `Library/Preferences/*.plist` does not meaningfully alter account state**. The only fields an attacker can tamper with locally:

- `PrefsKeys::uuid` — on mismatch the client triggers re-registration or recovery.
- `PrefsKeys::token` — the login credential. Replacing it with another user's token logs you in as them (equivalent to account theft).
- `PrefsKeys::consent` — flips consent state; not a cheat.
- `PrefsKeys::adsPriceWatchStarted` — desynchronizes a local ad-watch timer with the server offer; server validates `price->id` server-side so no real benefit.

Cheat-grade attacks require either the cloud `secret_token` leak or tampering with the GNS match traffic (blocked by AES-256-GCM + Ed25519 root CA — see [README.md §5](README.md#5-hardcoded-root-ca-multiplayer)).

## 4. Ubiquitous Key-Value Store is not a keychain

Worth stating explicitly: the cloud copy of `secret_token` is stored in iCloud KV — it syncs across devices under the same Apple ID but **is not** held in the iOS keychain. A rooted device with iCloud access can read it. The meta server treats this as a trust root for "recovery on same Apple ID", not for any hardware-backed attestation.

## 5. Summary table

| Item | Where | Encrypted at app layer? | Integrity | Scope |
|---|---|---|---|---|
| `uuid` | NSUserDefaults + iCloud KV | No | Plain equality check | Device → same-Apple-ID devices |
| `secret_token` | NSUserDefaults + iCloud KV | No | Plain equality check (`cloud == prefs`) | Account |
| `consent` | NSUserDefaults | No | — | Device |
| Ad-watch timers | NSUserDefaults | No | `price->id` compared server-side | Session |
| Main profile (inventory, currency, rank) | **Server-only** | — | Protobuf over HTTPS | Account |
| Match replay data | **Not stored locally** | — | — | — |

There is **no** bespoke save-file-encryption scheme, no HMAC, no PBKDF2, no hardware-backed-key wrap. Security of local state relies on iOS Data Protection and on the fact that the server is authoritative.
