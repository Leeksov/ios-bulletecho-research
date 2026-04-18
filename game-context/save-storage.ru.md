# Локальное хранение / save-файл

*English: see [save-storage.md](save-storage.md).*

## TL;DR

- **Локальный state**: абстрактный сервис `ZF3::IPreferences`. На iOS бэкенд — `NSUserDefaults` (стандартный plist в `Library/Preferences/<bundleid>.plist`, который iOS шифрует at-rest классом Data Protection C по умолчанию). **Application-layer шифрования и HMAC не обнаружено.**
- **Облачный save**: Apple iCloud key-value (`NSUbiquitousKeyValueStore`), хэндлер `-[ZFApplicationDelegate onUbiquitousKeyValueStoreDidChangeExternally:]` по `0x10373d78c`.
- **Источник истины**: сервер. `GetProfile` переинициализирует клиентский state на каждом запуске. Локально живёт только `secret_token`, UUID, consent-флаги и несколько таймеров рекламы.
- **Целостность**: runtime-ассерт `cloud->getString(secretKey) == preferences->getString(PrefsKeys::token)` сверяет local vs iCloud `secret_token`. Криптографической целостности (HMAC/подпись) нет.
- **Keychain игрой не используется**. Keychain-вызовы в бинаре принадлежат Firebase/GTMAppAuth; `secret_token` **не** защищён keychain'ом.

## Исправление предыдущей заметки

Раньше в документации говорилось про CRC32-защиту save-файла. **Это было неверно.** Строки `calculate_crc32`, `verify_crc32` и `"Restored data doesn't match checksum"` — из бандленного **zstd**, а не из save-слоя:

- `sub_103438590` (`calculate_crc32`) и `sub_1034385AC` (`verify_crc32`) — stub'ы неразрешённых символов, которые `exit(1)`; это zstd-ные entry-points, стрипнутые в этой сборке.
- `sub_103863AD8` — мапинг zstd-кодов ошибок в строку (код `22` → *"Restored data doesn't match checksum"*, код `20` → *"Corrupted block detected"* и т.д.). Это `ZSTD_getErrorName`.

Save-файл не закрывается CRC32 — это zstd-ошибки. Этот документ перекрывает предыдущую формулировку.

## 1. Сервис Preferences — `ZF3::IPreferences`

C++-сервис (ZFramework service abstraction). Доступ через `service<ZF3::IPreferences>()`.

Известные ассерты (→ имена ключей и назначение):

| Ключ | Инвариант | Назначение |
|---|---|---|
| `PrefsKeys::uuid` | `preferences->getString(PrefsKeys::uuid) == profile->uuid()` | UUID установки; сверяется с UUID загруженного профиля на каждом запуске. При несовпадении клиент идёт в re-registration / recovery. |
| `PrefsKeys::token` | `cloud->getString(secretKey) == preferences->getString(PrefsKeys::token)` | Per-profile `secret_token` — кешится локально, чтобы делать `Login` на cold start без ре-регистрации. |
| `PrefsKeys::consent` | `not preferences->hasKey(PrefsKeys::consent) or preferences->getBool(PrefsKeys::consent)` | Флаг GDPR / CCPA consent. |
| `PrefsKeys::adsPriceWatchStarted` | `preferences->getString(PrefsKeys::adsPriceWatchStarted) == price->id` | Текущий таймер "watch ad for X"; `price->id` связывает просмотр с оффером. |

Шифрования на уровне значений нет — ассерты сравнивают их как plain UTF-8.

### Backing store на iOS

Единственная iOS-specific обвязка prefs — через `NSUserDefaults` (ни SQLite, ни custom-prefs-файла не найдено). Куда пишется — `Library/Preferences/<bundle>.plist`, iOS шифрует at-rest под passcode устройства (Data Protection class C по умолчанию — доступно после first unlock).

**На уровне приложения ничего не шифруется**: ни `CCCrypt` / `SecKeyCreateEncryptedData` / `CryptoKit.AES.GCM` / `SecItemAdd` вызовов из ZF* путей.

## 2. Облачная синхронизация — `NSUbiquitousKeyValueStore`

- Class ref `classRef_NSUbiquitousKeyValueStore` по `0x104ac6370` — в `-[ZFApplicationDelegate application:didFinishLaunchingWithOptions:]` (`0x10373c928`) и `sub_10377B658`.
- Наблюдатель изменений:
  ```objc
  // 0x10373d78c
  -[ZFApplicationDelegate onUbiquitousKeyValueStoreDidChangeExternally:]
  → логирует "Got KeyValueStoreDidChangeExternally event."
  → бросает payload в ZFramework event-bus
    (sub_103725298 + sub_1037249A0 с кодом dword_104C693B8)
  ```
- **Зачем**: межустройственная синхронизация `secret_token` + UUID, чтобы при переустановке под тем же Apple ID юзер восстанавливал аккаунт без ручного binding'а (Sign in with Apple тоже есть — `startAppleSignInWithCompletion:` в `ZFViewController`).
- Именно из-за iCloud KV в ассерте есть `cloud->getString(secretKey)` — local и cloud должны совпадать, иначе профиль считается перенесённым.

**Шифрование**: значения iCloud KV идут по TLS и at-rest управляются Apple-ом. Клиент ничего поверх не шифрует.

## 3. Что реально важно для чита

Поскольку **весь** state профиля (инвентарь, валюта, статы, матчи) живёт на сервере и вытягивается `GetProfile`-ом, **редактирование `Library/Preferences/*.plist` не меняет состояние аккаунта**. Единственные поля, с которыми атакующий может что-то сделать локально:

- `PrefsKeys::uuid` — при несовпадении клиент идёт в ре-регу / recovery.
- `PrefsKeys::token` — credentials логина. Заменить на токен другого юзера = войти как он (= кража аккаунта).
- `PrefsKeys::consent` — флипит consent; не чит.
- `PrefsKeys::adsPriceWatchStarted` — рассинхронизирует локальный ad-watch-таймер с серверным оффером; `price->id` валидируется на сервере, реальной выгоды нет.

Cheat-уровневая атака требует либо утечки `secret_token` из iCloud, либо подмены GNS-трафика (блокируется AES-256-GCM + Ed25519 root CA — см. [README.ru.md §5](README.ru.md#5-зашитый-root-ca-мультиплеер)).

## 4. iCloud KV — это не keychain

Явно подчёркиваю: cloud-копия `secret_token` хранится в iCloud KV, синхронизируется между устройствами под одним Apple ID, но **не** лежит в iOS keychain. Рутованное устройство с доступом к iCloud её прочитает. Сервер считает это trust-root'ом "recovery по тому же Apple ID", а не hardware-backed аттестацией.

## 5. Сводная таблица

| Что | Где | App-layer шифрование? | Целостность | Scope |
|---|---|---|---|---|
| `uuid` | NSUserDefaults + iCloud KV | Нет | Plain equality | Устройство → устройства под тем же Apple ID |
| `secret_token` | NSUserDefaults + iCloud KV | Нет | Plain equality (`cloud == prefs`) | Аккаунт |
| `consent` | NSUserDefaults | Нет | — | Устройство |
| Ad-watch таймеры | NSUserDefaults | Нет | `price->id` сверяется сервером | Сессия |
| Основной профиль (инвентарь, валюта, ранг) | **Только сервер** | — | Protobuf по HTTPS | Аккаунт |
| Реплеи матчей | **Локально не хранятся** | — | — | — |

Кастомной save-шифровки, HMAC, PBKDF2, hardware-backed key-wrap'а нет. Безопасность локального state'а опирается на iOS Data Protection и на то, что источник истины — сервер.
