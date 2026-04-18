# Детект sideload

**Не найдено.** Бинарник не проверяет происхождение из App Store.

*English: see [README.md](README.md).*

## Что подсказывают строки (и почему они не то, чем кажутся)

| Строка | Адрес | Реальная роль |
|---|---|---|
| `embedded.mobileprovision` | `0x103da73e1` | Несвязанный литерал в `__cstring`. Ни одного `xref` из кода. Скорее всего мёртвая константа из resource-таблицы какого-то фреймворка. |
| `appStoreInsideLoaded` | `0x103e0d8c6` | Obj-C **селектор** фичи IronSource *AppStoreInside* (in-app StoreKit-оверлей). Соседи: `ISAppStoreInsideSession`, `ISAppStoreInsideSKStoreViewControllerAdapter`, `ISAppStoreInsideCustomViewControllerAdapter`. **Не** индикатор sideload. |
| `_MASReceipt` / `sandboxReceipt` | n/a | Отсутствуют. |
| `iTunesMetadata.plist` | n/a | Отсутствуют. |

## Косвенные "provenance"-входы

Vungle SDK собирает device-info включая `isJailBroken`, `advertiserId`, `systemVersion`, `localTime`, carrier и т.д. (формат-строка на `0x103dfaddd`) — ни одно собранное поле не несёт App Store / TestFlight-провенанс. Проверок IDFV / URL'а рецепта нет.

## Что из этого следует

Пересобранный или sideload'нутый IPA (AltStore, TrollStore, Sideloadly, Scarlet и т.д.) прoходит клиентскую логику приложения нетронутым, пока jailbreak-сканеры возвращают чисто. Серверная анти-фрод-логика не зависит от клиента — она должна опираться на IP/device-reputation и ad-network-fingerprinting.
