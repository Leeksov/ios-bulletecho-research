# Криптография — где и как используется

Линкованы две библиотеки: `libcommonCrypto.dylib` (C-API в BSD-стиле) и Swift `CryptoKit`. Основные потребители — встроенные ad-SDK; сама игра почти не использует криптографию, кроме хеширования для cache-ключей и TLS-клиента без пиннинга.

*English: see [README.md](README.md).*

Два подраздела:
- [README.ru.md](README.ru.md) — использование CommonCrypto / CryptoKit по call-site (этот файл).
- [keys.ru.md](keys.ru.md) — **инвентарь всех зашитых ключей и "похожих на ключи" констант** (для секретов сразу сюда).

## 1. Инвентарь по символам

| API | Вызывающих |
|---|---|
| `CCCrypt` (one-shot AES) | 6 |
| `CCCryptorCreate/Update/Final` (streaming) | 1 Pangle-контекст |
| `CCHmac` (one-shot) | 2 (TikTok, Google) |
| `CCHmacInit/Update/Final` (streaming) | 1 Pangle-контекст |
| `CC_MD5` | 12 — почти везде хеширование cache-имён |
| `CC_SHA1` | 4 — Firebase/Chartboost/STK |
| `CC_SHA256` | 14 — TikTok, Startapp, AppMeasurement, UnityAds, Google OIDC |
| `CC_SHA512` | generic Swift helpers |
| `SecRandomCopyBytes` | 5 |
| `SecKeyCreateEncryptedData` | 1 (Google Ads blob encryption) |
| Swift `CryptoKit.HashFunction.update/finalize` | ≈ 8 Swift-вызовов |

## 2. Главные сайты

### 2.1 Google Ads "blob encryption" — гибрид RSA+AES — `sub_10078F604`

Самая структурированная криптография в бинаре. Шифрует ad-request-пейлоуд перед отправкой.

```
rand_key[16]  = SecRandomCopyBytes(16)        ← AES-ключ
rand_iv[16]   = SecRandomCopyBytes(16)        ← AES IV
rand_mac[16]  = SecRandomCopyBytes(16)        ← HMAC-ключ

// 1) AES-CBC/ECB-PKCS7 (CCCrypt algorithm=0=kCCAlgorithmAES128, options=1=PKCS7)
ct = CCCrypt(encrypt, AES128, PKCS7, rand_key, 16, rand_iv, plaintext)

// 2) RSA-1024 public-key wrap для rand_key
pub_der      = base64_decode(settings["blob_k"])
pub_hash5    = base64_decode(settings["blob_kb"])         // ровно 5 байт
pub          = SecKeyCreateWithData(pub_der, {kClass:Public, kType:RSA, kSizeInBits:1024})
wrapped_key  = SecKeyCreateEncryptedData(pub, /*alg=*/-1 /*RSAEncryptionRaw?*/, rand_key_blob)

// 3) HMAC (sub_10078FD4C) по [rand_iv | ct] с ключом rand_mac
mac = HMAC(rand_mac, rand_iv | ct)

// 4) фрейм на выход
blob = pub_hash5 | wrapped_key | rand_iv | mac | ct
return base64(blob).replaceAll("=", "")
```

Наблюдения:
- Симметричный ключ — **свежий на каждый вызов** из `SecRandomCopyBytes`, реюза нет.
- Публичный ключ для RSA-wrap'а — **серверно-управляемый** через GAD-настройки (`blob_k`). Ротация — просто config-push.
- 5-байтный хеш ключа в `blob_kb` — key-ID для серверной маршрутизации дешифровки.
- Селектор RSA-алгоритма — `(SecKeyAlgorithm)-1`, говорит Security.framework выбрать "raw" RSA-шифрование (без OAEP). Слабовато для больших payload'ов, но для обёртки 16-байтового AES-ключа норм.

См. [snippets/sub_10078F604.c](../snippets/sub_10078F604.c).

### 2.2 IronSource `LPMCrypto` — двухярусный AES-256

`-[NSData ISAES256EncryptWithKey:]` (и `-Decrypt`) на `0x100c8f36c` / `0x100c8f544`:

```objc
if ([[[ISMediationServices sharedInstance].provider epServiceProvider] shouldUseLPMCrypto]) {
    // современный путь: Swift `IronSource.LPMCrypto.encryptWithData:key:error:`
    return [LPMCrypto encryptWithData:self key:[keyStr dataUsingEncoding:UTF8] error:nil];
}
// легаси-путь: AES-256 ECB + PKCS7
char  key[33] = {0};  // NUL-terminated 32-byte ASCII
[keyStr getCString:key maxLength:33 encoding:UTF8];
CCCrypt(kCCEncrypt, kCCAlgorithmAES128, kCCOptionPKCS7Padding,  // note: 128 const для AES-all
        key, kCCKeySizeAES256, /*iv=*/NULL,                     // ECB!
        self.bytes, self.length, out, out_cap, &out_len);
```

Наблюдения:
- Легаси-путь — **AES-256-ECB** (NULL IV + `kCCModeECB` неявно, когда iv=NULL в `CCCrypt`). ECB выдаёт повторы — плохо для структурированных payload'ов.
- Ключ получают **ASCII→bytes** (`getCString:encoding:UTF8`), KDF нет. Энтропия ключа — только то, что в UTF-8-строке.
- Новый `LPMCrypto` Swift-класс (в `_TtC10IronSource9LPMCrypto`) — исправленный путь; включается серверным флагом `shouldUseLPMCrypto`.

### 2.3 Mintegral `+[MTGBase os:k:i:]` — AES CBC/PKCS7

```objc
+[MTGBase os:plaintext k:key i:iv]  →  CCCrypt(encrypt,
                                               key.length ∈ {16, 24, 32}  ⇒ AES-128/192/256,
                                               PKCS7 padding,
                                               key.bytes, key.length,
                                               iv.bytes /* должен быть 16 */,
                                               plaintext, ciphertext);
```

Валидирует все три длины ключа; иначе отказ. IV на случайность не проверяется — считает, что вызывающий знает, что делает.

### 2.4 Startapp `-[NSData stk_AESPKCS7PaddingEncryptedDataWithKey:initialVector:]`

Та же форма что и MTGBase, но без валидации длины ключа. Используется в классах `STK*`.

### 2.5 Pangle/PAG streaming-крипта — `sub_100FE782C` + `sub_100FE79E8`

Маленькая стейт-машина вокруг потоковых примитивов:

```c
// HMAC init (CCHmacInit)
switch (ctx->hash_id) {      // лежит по +392
    case 20: alg = kCCHmacAlgSHA1;   break;
    case 23: alg = kCCHmacAlgSHA256; break;
    default: return ERR;
}
CCHmacInit(ctx, alg, key, keylen);

// Cryptor init (CCCryptorCreate) — direction=decrypt, mode=ECB
CCCryptorCreate(alg=a1, mode=0 /*ECB*/, op=kCCDecrypt, key, keylen, /*iv=*/0, &ctx->cryptor);
```

Mode `0` = `kCCModeECB`. В сочетании с decrypt-only это выглядит как pipeline для расшифровки ad-креативов / ассетов — сервер шлёт ECB-шифр + отдельный HMAC (encrypt-then-MAC).

### 2.6 TikTok HMAC-SHA256 — `+[TikTokCypher hmacSHA256WithSecret:content:]`

```objc
CCHmac(kCCHmacAlgSHA256,  // = 2
       secret.UTF8String, strlen,
       content.UTF8String, strlen,
       mac);
return [[NSData dataWithBytes:mac length:32] base64EncodedStringWithOptions:0];
```

Стандарт. Используется для подписания ad-analytics-евентов.

### 2.7 MD5 для cache-ключей (не security)

`-[MTGImageCache cachedFileNameForKey:]`, `-[MTGFileCache cachedFileNameForKey:]`, `-[PAGLOTFileCacheImp md5HexDigest:]`, `-[MTGBaseDownloadTask md5Key]` и т.д. — просто MD5-hex от URL/path. Не криптография; упомянуто, чтобы не перепутать.

### 2.8 Swift CryptoKit

Потребители:
- `UnityAds.CryptoKitHasher` (Swift-класс) — `SHA256.hash(data:)` для подписи ad-events.
- `sub_100F5*` / `sub_100F6*` — ~6 Pangle/PAG-совместимых Swift-хешеров.
- `sub_1000C*` — Swift-хелперы UnityAds.

Паттерн на каждом сайте:
```swift
var h = SHA256()
h.update(bufferPointer: UnsafeRawBufferPointer(...))  // Tj witness
let d: SHA256.Digest = h.finalize()
```
(или `SHA384`, `SHA512` — metadata всех трёх Digest-типов есть в бинаре.)

Использования `CryptoKit.SymmetricKey` / `AES.GCM` / `ChaChaPoly.seal` не замечено — симметричное шифрование эксклюзивно на CommonCrypto.

## 3. Случайность

`SecRandomCopyBytes` (нормальный iOS CSPRNG) используется:
- Google Ads blob encryption (`sub_10078F604`) — 48 байт (key+iv+mac).
- Pangle (`sub_100FE7694`).
- Google OIDC (`+[OIDTokenUtilities randomURLSafeStringWithSize:]`) — PKCE-verifier.
- Firebase AppMeasurement (`+[APMNumericUtil randomInt64]`).
- `sub_103426228` — ZFramework-внутреннее.

`arc4random` для ключевого материала не используется; небезопасный `rand()` для ключей — нет.

## 4. Derivation / хранение ключей

Импорта `CCKeyDerivationPBKDF` нет — **PBKDF2 в бинаре отсутствует**. Ключи берутся:
- Из `SecRandomCopyBytes` (Google Ads blob).
- Из remote-config (`GADSettings` `blob_k` и т.д.).
- Из литералов / строковых полей, конвертированных через `dataUsingEncoding:` (IronSource legacy) — **слабое звено**: если ключ строка, его можно достать из бинаря.
- Через `Security.framework`-доступ к keychain — `SecItemCopyMatching` / `SecItemAdd` присутствуют, но здесь не разбирались.

## 5. Итог

- **Крипта самой игры**: почти никакой; MD5 + SHA256 для cache-ключей и TLS-клиент без пиннинга.
- **Самая сильная SDK-крипта**: Google Ads blob (гибрид RSA+AES, свежие симметричные ключи, серверно-ротируемый RSA).
- **Самая слабая SDK-крипта**: IronSource legacy AES-256-ECB с ASCII-ключами-строками — ECB-режим + ключ-строка лёгко восстанавливаются. Новый `LPMCrypto` путь включается удалённым флагом, старые установки всё ещё могут попадать в легаси-ветку.
- **PBKDF2 нет, AES-GCM нет, authenticated encryption нет.** Целостность прикручивается отдельным HMAC (Google Ads, Pangle).
