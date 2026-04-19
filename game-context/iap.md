# In-App Purchases (IAP)

*Русская версия: [iap.ru.md](iap.ru.md).*

## TL;DR

- Standard StoreKit 1 flow wrapped in `ZFStoreKitWorker` (Obj-C).
- On successful transaction: client reads `[NSBundle mainBundle].appStoreReceiptURL`, base64-encodes the receipt blob, passes `(productId, transactionId, receiptBase64)` up to a C++ delegate for **server-side receipt validation**.
- Transaction is only marked `finishTransaction:` (→ `completeTransaction:`) **after** the server acknowledges grant. Until then `-[ZFStoreKitWorker completeTransaction:]` is skipped — correct anti-refund behavior.
- `SKReceiptRefreshRequest` is available for reloading a missing/invalidated receipt.
- Apple EU external-purchase support wiring (`readyForExternalPurchases`, `paymentQueue:shouldAddStorePayment:forProduct:`) is present.
- **No on-device receipt decoding / signature verification** (no PKCS#7 / X509 parsing of the receipt blob in this code path) — the server does it.
- The shop is **hybrid**: in addition to StoreKit IAP, the app embeds an external web shop at `https://shop.bulletecho.game/` (WKWebView), likely for web-rate-lower offers.

## 1. Class surface — `ZFStoreKitWorker`

Single Obj-C class, ZeptoLab-owned, at `0x1037192B0`..`0x10371b980`.

Methods (implementation addresses):

| Address | Method | Purpose |
|---|---|---|
| `0x1037192B0` | `init:` | Wire up with a C++ delegate (ptr) |
| `0x103719360` | `requestProducts:` | Build and start `SKProductsRequest` for given product IDs |
| `0x103719484` | `refreshReceipt` | Create `SKReceiptRefreshRequest`, set delegate self, start |
| `0x103719528` | `restoreCompletedTransactions` | Standard restore flow |
| `0x103719574` | `notifyStoreLocale:` | Push storefront/locale to C++ delegate |
| `0x10371976C` | `requestStorefront` | Read `SKPaymentQueue.storefront` and forward |
| `0x1037199D0` | `paymentQueueDidChangeStorefront:` | Storefront change → notify delegate |
| `0x103719B2C` | `productsRequest:didReceiveResponse:` | Receive product metadata → forward |
| `0x10371A234` | `request:didFailWithError:` | Product / receipt request errors |
| `0x10371A548` | `paymentQueue:updatedTransactions:` | Route each `SKPaymentTransaction` to success / fail / restored |
| `0x10371A7A4` | `paymentQueue:shouldAddStorePayment:forProduct:` | App Store promoted IAP gate |
| `0x10371A8C4` | `completeTransaction:` | Call `SKPaymentQueue finishTransaction:` |
| `0x10371A940` | `onSucceededTransaction:` | **Receipt capture + delegate notify** |
| `0x10371ACE4` | `onFailedTransaction:` | Error surfacing |
| `0x10371B07C` | `onRestoredTransaction:` | Restore-branch analogue |
| `0x10371B420` | `requestDidFinish:` | Product / refresh request finished |
| `0x10371B7B8` | `paymentQueueRestoreCompletedTransactionsFinished:` | Restore done |
| `0x10371B840` | `paymentQueue:restoreCompletedTransactionsFailedWithError:` | Restore failed |

Properties: `delegate`, `products`, `productsRequest`, `refreshRequest`, `deferredTransactions`, `deferredPayments`, `readyForExternalPurchases`.

`deferredTransactions` / `deferredPayments` cover Ask-to-Buy / family sharing: a pending transaction parked in the queue until parental approval lands.

## 2. Successful purchase path — `onSucceededTransaction:`

From `0x10371A940`:

```objc
- (void)onSucceededTransaction:(SKPaymentTransaction *)tx {
    auto *delegate = [self delegate];          // C++ shared_ptr-ish struct
    if (!delegate) return;

    NSString *productId     = tx.payment.productIdentifier;
    NSString *transactionId = tx.transactionIdentifier;

    NSURL *receiptURL = [[NSBundle mainBundle] appStoreReceiptURL];
    if (receiptURL) {
        NSData   *receiptData   = [NSData dataWithContentsOfURL:receiptURL];
        NSString *receiptBase64 = [receiptData base64EncodedStringWithOptions:0];

        // C++ delegate callback:
        //   delegate->onPurchaseSuccess(productId, transactionId, receiptBase64)
        (*delegate->vtable->onSuccess)(delegate, productId, transactionId, receiptBase64);

        // Emit 'purchase_succeeded' event onto ZFramework event bus
        sub_1037249A0(services[dword_104B41568], dword_104C691A8, {productId, txId, receiptBase64});

        // Ask the delegate whether the purchase was "accepted"
        //   (server validation result):
        BOOL accepted = (*delegate->vtable->isAccepted)(delegate, productId);
        if (!accepted) {
            // leave in the SKPaymentQueue → retry on next launch
        } else {
            [self completeTransaction:tx];    // finishTransaction:
        }
    }
}
```

Points of note:

- The receipt blob (`receiptData`) is **opaque** to the client — it's Apple-signed PKCS#7 and only the server parses it. No `SecStaticCodeCheckValidity`, no PKCS#7 parsing in-binary.
- `completeTransaction:` is called **only after the delegate confirms acceptance**. If the C++ delegate returns "not accepted" (e.g. server offline, server rejects), the transaction stays unfinished and re-queues on next `paymentQueue:updatedTransactions:`. This is the recommended Apple pattern.

## 3. Failure / restore paths

- `onFailedTransaction:` — logs error and finishes the transaction (no money changed hands).
- `onRestoredTransaction:` — mirrors success path (delegate validates, then finish).
- `paymentQueue:restoreCompletedTransactionsFailedWithError:` / `...Finished:` — terminal states surfaced to the delegate.

## 4. Product catalog

- `+[NSData dataWithContentsOfURL:]` used to fetch receipt only; product prices / descriptions come from `SKProduct` directly, localized.
- Server-side offer catalogue is separate from StoreKit: see `https://client-s3.zeptodev.com/clientside.offers.be` (offer blob fetched at startup) and the shop WKWebView at `https://shop.bulletecho.game/`.

## 5. Promoted IAPs + unused external-purchase scaffolding

- `paymentQueue:shouldAddStorePayment:forProduct:` is the standard **Promoted In-App Purchase** delegate callback (StoreKit 1, iOS 11+). When a user taps a promoted IAP inside the App Store, the app gets to decide whether to queue the purchase. Not related to EU external-purchase; this is the long-standing API.
- `readyForExternalPurchases` is a property name whose semantics could not be verified from static analysis alone — the app could use it for its own "are we ready to handle a deferred transaction" flag, or it could be scaffolding for Apple's `com.apple.developer.storekit.external-purchase` entitlement (iOS 17.4+ EU). Actual entitlement declaration lives in `embedded.mobileprovision` / the code-signature and was not inspected here. Treat as undetermined.

## 6. BEMetaProtocol integration

The meta-protocol schema references offers by type:

- `BEMetaProtocol.Offer.InAppIdOfferPrice` — associates a server offer with an App Store product ID.
- `BEMetaProtocol.ShopProduct.OfferContent / CurrencyContent / FreeChestContent / PremiumChestContent / ShopRouletteContent / BattlePassContent / SubscriptionContent / AdsSpinnerContent / DailyLoginBonusContent / CalendarProductContent / NoAdsOfferContent / ChainOfferContent / ContentCreatorProgramProductContent` — 12 distinct shop-product shapes.
- `BEMetaProtocol.Price` / `BEMetaProtocol.AdsPrice` / `BEMetaProtocol.ShopTimer` — price and timer metadata.
- `BEMetaProtocol.Offer.InAppIdOfferPrice` — server offer with StoreKit product-id binding.

So the flow is:
1. Client receives offer catalog via meta protocol (`GetConfig` or server push).
2. Client calls `requestProducts:` with product IDs extracted from `InAppIdOfferPrice`.
3. User taps buy → `SKPaymentQueue addPayment:` → purchase completes.
4. Client posts the base64 receipt + transactionId to the server; server validates with Apple, grants the offer content, returns confirmation.
5. Client calls `completeTransaction:`.

## 7. Security posture

| Concern | Status |
|---|---|
| Receipt forgery on-device | Not applicable — server validates with Apple |
| Receipt replay | Server-side deduplication by `transactionIdentifier` is expected (observable in protocol naming but not client-side) |
| Ask-to-Buy parental deferral | Handled via `deferredTransactions` |
| Double-credit on restore | `onRestoredTransaction` path feeds same delegate; server must idempotently resolve |
| External purchase diversion | Plumbing present (`readyForExternalPurchases`); gated by entitlement + server flag |
| Receipt leakage over network | **Sent over non-pinned HTTPS** — the same meta channel. MITM-capable attacker can copy receipts (they're single-use, so not hugely useful, but still) |

Overall the IAP wiring is orthodox: client ships receipt base64, server validates with Apple, client finishes transaction on server-acknowledged grant. No on-device signature verification, no local ledger that an attacker could forge.
