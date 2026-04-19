# In-App Purchases (IAP)

*English: see [iap.md](iap.md).*

## TL;DR

- Обычный StoreKit 1 flow, обёрнутый в Obj-C класс `ZFStoreKitWorker`.
- На успешную транзакцию: клиент читает `[NSBundle mainBundle].appStoreReceiptURL`, base64-кодирует блоб чека, передаёт `(productId, transactionId, receiptBase64)` в C++-делегат для **серверной валидации**.
- `finishTransaction:` (→ `completeTransaction:`) вызывается **только** после подтверждения от сервера. До того `-[ZFStoreKitWorker completeTransaction:]` не зовётся — правильное anti-refund поведение.
- Есть `SKReceiptRefreshRequest` для перезагрузки отсутствующего/неверного чека.
- Поддержка Apple EU external-purchase (`readyForExternalPurchases`, `paymentQueue:shouldAddStorePayment:forProduct:`) разведена.
- **На девайсе нет декодирования / проверки подписи чека** (ни PKCS#7, ни X509 не парсятся) — это делает сервер.
- Магазин **гибридный**: помимо StoreKit-IAP в приложении есть внешний веб-шоп `https://shop.bulletecho.game/` (WKWebView), скорее всего под web-rate офферы.

## 1. Поверхность класса `ZFStoreKitWorker`

Один Obj-C класс от ZeptoLab по `0x1037192B0`..`0x10371b980`.

Методы (адреса реализаций):

| Адрес | Метод | Назначение |
|---|---|---|
| `0x1037192B0` | `init:` | Привязка C++-делегата |
| `0x103719360` | `requestProducts:` | `SKProductsRequest` по списку product-id |
| `0x103719484` | `refreshReceipt` | `SKReceiptRefreshRequest`, делегат self, start |
| `0x103719528` | `restoreCompletedTransactions` | Стандарт restore |
| `0x103719574` | `notifyStoreLocale:` | Пушит storefront/locale в делегат |
| `0x10371976C` | `requestStorefront` | Читает `SKPaymentQueue.storefront` |
| `0x1037199D0` | `paymentQueueDidChangeStorefront:` | Изменение storefront → нотификация |
| `0x103719B2C` | `productsRequest:didReceiveResponse:` | Метаданные продуктов → наверх |
| `0x10371A234` | `request:didFailWithError:` | Ошибки product/receipt |
| `0x10371A548` | `paymentQueue:updatedTransactions:` | Роутер `SKPaymentTransaction` → success / fail / restored |
| `0x10371A7A4` | `paymentQueue:shouldAddStorePayment:forProduct:` | Promoted IAP гейт |
| `0x10371A8C4` | `completeTransaction:` | `SKPaymentQueue finishTransaction:` |
| `0x10371A940` | `onSucceededTransaction:` | **Захват receipt + нотификация делегата** |
| `0x10371ACE4` | `onFailedTransaction:` | Обработка ошибок |
| `0x10371B07C` | `onRestoredTransaction:` | Аналог для restore |
| `0x10371B420` | `requestDidFinish:` | Завершение product/refresh запроса |
| `0x10371B7B8` | `paymentQueueRestoreCompletedTransactionsFinished:` | Restore done |
| `0x10371B840` | `paymentQueue:restoreCompletedTransactionsFailedWithError:` | Restore failed |

Properties: `delegate`, `products`, `productsRequest`, `refreshRequest`, `deferredTransactions`, `deferredPayments`, `readyForExternalPurchases`.

`deferredTransactions` / `deferredPayments` — Ask-to-Buy / family sharing: покупка залипает в очереди до родительского одобрения.

## 2. Успешная покупка — `onSucceededTransaction:`

Из `0x10371A940`:

```objc
- (void)onSucceededTransaction:(SKPaymentTransaction *)tx {
    auto *delegate = [self delegate];          // C++ shared_ptr-ish структура
    if (!delegate) return;

    NSString *productId     = tx.payment.productIdentifier;
    NSString *transactionId = tx.transactionIdentifier;

    NSURL *receiptURL = [[NSBundle mainBundle] appStoreReceiptURL];
    if (receiptURL) {
        NSData   *receiptData   = [NSData dataWithContentsOfURL:receiptURL];
        NSString *receiptBase64 = [receiptData base64EncodedStringWithOptions:0];

        // C++ делегат:
        //   delegate->onPurchaseSuccess(productId, transactionId, receiptBase64)
        (*delegate->vtable->onSuccess)(delegate, productId, transactionId, receiptBase64);

        // Эмитим 'purchase_succeeded' событие в ZFramework event-bus
        sub_1037249A0(services[dword_104B41568], dword_104C691A8, {productId, txId, receiptBase64});

        // Спрашиваем делегат — "покупка принята?" (т.е. сервер валидировал)
        BOOL accepted = (*delegate->vtable->isAccepted)(delegate, productId);
        if (!accepted) {
            // оставляем в SKPaymentQueue → повторим на следующем запуске
        } else {
            [self completeTransaction:tx];    // finishTransaction:
        }
    }
}
```

Важно:

- `receiptData` для клиента **непрозрачный** — это Apple-подписанный PKCS#7, только сервер его парсит. Ни `SecStaticCodeCheckValidity`, ни PKCS#7-разбора в бинаре нет.
- `completeTransaction:` зовётся **только после подтверждения от делегата**. Если делегат вернул "не принято" (сервер недоступен / отказал) — транзакция остаётся незавершённой и вернётся на следующем `paymentQueue:updatedTransactions:`. Это рекомендованный Apple-ом паттерн.

## 3. Failure / restore

- `onFailedTransaction:` — логирует и финишит транзакцию (денег не списано).
- `onRestoredTransaction:` — зеркало success-пути (сервер валидирует, затем финиш).
- `paymentQueue:restoreCompletedTransactionsFailedWithError:` / `...Finished:` — терминальные состояния восстановления в делегат.

## 4. Каталог продуктов

- `+[NSData dataWithContentsOfURL:]` используется только для чтения чека; цены / описания приходят из `SKProduct` локализованно.
- Серверный каталог офферов — отдельно от StoreKit: см. `https://client-s3.zeptodev.com/clientside.offers.be` (блоб оферов на старте) и WKWebView-шоп `https://shop.bulletecho.game/`.

## 5. Promoted IAP + неподтверждённая external-purchase-обвязка

- `paymentQueue:shouldAddStorePayment:forProduct:` — стандартный **Promoted In-App Purchase** delegate-callback StoreKit 1 (iOS 11+). Когда юзер тапает промо-IAP внутри App Store, приложение решает, ставить ли покупку в очередь. К EU external-purchase отношения не имеет, это старое API.
- `readyForExternalPurchases` — property, семантику которого по статике не проверить: приложение может использовать его для собственного "готов ли обработать deferred-транзакцию" флага, либо это обвязка под Apple-ный entitlement `com.apple.developer.storekit.external-purchase` (iOS 17.4+ EU). Реальная декларация entitlement'а живёт в `embedded.mobileprovision` / code-signature, здесь не проверял. Считаем undetermined.

## 6. Интеграция с BEMetaProtocol

В meta-протоколе офферы завязаны на StoreKit через:

- `BEMetaProtocol.Offer.InAppIdOfferPrice` — связывает серверный оффер с App Store product ID.
- `BEMetaProtocol.ShopProduct.OfferContent / CurrencyContent / FreeChestContent / PremiumChestContent / ShopRouletteContent / BattlePassContent / SubscriptionContent / AdsSpinnerContent / DailyLoginBonusContent / CalendarProductContent / NoAdsOfferContent / ChainOfferContent / ContentCreatorProgramProductContent` — 12 разных форм shop-продукта.
- `BEMetaProtocol.Price` / `BEMetaProtocol.AdsPrice` / `BEMetaProtocol.ShopTimer` — цены и таймеры.

Flow:
1. Клиент получает оффер-каталог через meta (`GetConfig` или server-push).
2. Зовёт `requestProducts:` с product-id из `InAppIdOfferPrice`.
3. Юзер жмёт buy → `SKPaymentQueue addPayment:` → покупка успешна.
4. Клиент постит base64 чека + transactionId на сервер; сервер валидирует у Apple, выдаёт контент, отвечает подтверждением.
5. Клиент зовёт `completeTransaction:`.

## 7. Security posture

| Угроза | Статус |
|---|---|
| Подделка чека на устройстве | Не применимо — валидация у Apple |
| Replay чека | Предполагается server-side дедуп по `transactionIdentifier` (видно из протокола, но не client-side) |
| Ask-to-Buy deferral | Покрыт `deferredTransactions` |
| Двойная выдача на restore | `onRestoredTransaction` идёт в тот же делегат; сервер должен резолвить идемпотентно |
| External purchase diversion | Инфраструктура есть (`readyForExternalPurchases`); гейт по entitlement + server-flag |
| Утечка чека по сети | **Идёт по HTTPS без пиннинга** — тот же meta-канал. Атакующий с MITM может скопировать чек (single-use, но всё же) |

В целом IAP-обвязка ортодоксальная: клиент шлёт чек base64, сервер валидирует у Apple, клиент финишит транзакцию после acknowledged grant. On-device проверки подписи нет, локального ledger'а, который атакующий мог бы подделать, тоже нет.
