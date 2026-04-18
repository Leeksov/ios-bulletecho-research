# Sideload detection

*Русская версия: [README.ru.md](README.ru.md).*

**None found.** The binary does not check App Store provenance.

## What the strings suggest (and why they aren't what they look like)

| String | Address | Actual role |
|---|---|---|
| `embedded.mobileprovision` | `0x103da73e1` | Unreferenced literal in `__cstring`. No `xref` from code. Likely a dead constant from a framework resource string table. |
| `appStoreInsideLoaded` | `0x103e0d8c6` | Obj-C **selector** for IronSource's *AppStoreInside* feature (in-app StoreKit overlay). Neighbors: `ISAppStoreInsideSession`, `ISAppStoreInsideSKStoreViewControllerAdapter`, `ISAppStoreInsideCustomViewControllerAdapter`. **Not** a sideload indicator. |
| `_MASReceipt` / `sandboxReceipt` | n/a | Absent. |
| `iTunesMetadata.plist` | n/a | Absent. |

## Indirect provenance inputs

The Vungle SDK collects device info including `isJailBroken`, `advertiserId`, `systemVersion`, `localTime`, carrier, etc. (format string at `0x103dfaddd`) — none of the collected fields carry App Store / TestFlight provenance. No IDFV / receipt URL check.

## Implication

A re-signed or sideloaded IPA (AltStore, TrollStore, Sideloadly, Scarlet, etc.) passes through the app's client-side logic unchanged as long as the jailbreak scanners return clean. Server-side anti-fraud decisions are unaffected by the client binary — they must rely on IP/device reputation and ad-network fingerprinting instead.
