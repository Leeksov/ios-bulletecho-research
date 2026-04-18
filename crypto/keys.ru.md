# Зашитые ключи и "почти-ключи"

*English: see [keys.md](keys.md).*

Просканированы все байты в `__cstring` / `__TEXT,__const`, похожие на ключ. Ниже — что реально хранится в бинаре vs. что на самом деле просто *имя поля*, в котором встречается `key`/`secret`.

## 1. RSA-3072 pubkey для Google Ads "SDK Core"

Место: `CFSTR(…)` внутри `sub_10084E8D4` по `0x10084ea54`; строка по `0x103dae14c`.

```
MIIBigKCAYEAuHy5y67Io0Q+Chw/70xMM6QOWaBk7a1bSoG8dkORs8yrFBKC/6XpJ1nP0XnGt1tv
UBq/nLLLuAtaJN9ONzaxSajaYxr1itHGMBJEtsAlW10CJgyiPYpOjGTyODRtTW9mVN14p3uQ00CL
NLUzsrkKjZwl4Wk14/6bBdQjh/6Em8i1cfQsHeNKQklCtRhVueocIeamakViYlCGLaV+xwKnLSA8
hCF7I36nXb7C0UJGpa1LZmNrwalYYCxq4GfE6LmVkkfwO8fCnD/eKoeonoVXSq483d6e6gZ1W0DZ
6vm/d0v0A7Cv2YkPhjUcq2Xh/mZ6ScAXMs2h/fKRZDkvCBke926aiXBQdwEjLVzmbh7UKcymeqdM
/yo3atkpDhAKyyMLOnAl3C5USo09IN58bRP60DlQo1uTOKWmwlWRraWH7d5SdxpWn5q+Ya+tCmQZ
LjQMPBL7h3tMn2l0P5jncwUDPU2SXubGfnRqrh97+j0WHfZ2Q+S24ybMcqMySzDIfenlAgMBAAE=
```

- DER разобран: `SEQUENCE { modulus (3072 bits), exponent 0x010001 }`. Классический PKCS#1 `RSAPublicKey`.
- Начало модуля: `b87cb9cbaec8a3443e0a1c3fef4c4c33a40e59a064edad5b4a81bc764391b3cc…`
- Exponent: 65537 (0x010001).

Использование — `sub_10084E8D4`:

1. Клиент качает HTML/JS "SDK Core" AdMob'а с удалённого URL (тело = `data`).
2. Ответ несёт заголовок `x-goog-signature-sdk-1` (строка по `0x103dae40e`) с подписью.
3. Клиент строит `SecKey` из модуля через `SecKeyCreateWithData({kSecAttrKeyClass: Public, kSecAttrKeyType: RSA, kSecAttrKeySizeInBits: 3072}, …)`.
4. Вызывает `SecKeyVerifySignature(pub, (SecKeyAlgorithm)-1, data, signature, &err)`. Пускает на success.
5. Парсит payload как `"<timestamp_ms>:<html>"`, отклоняет если `|now − timestamp_ms|` превышает `sdk_core_signataure_max_age` из `GADSettings`.
6. Грузит HTML в `GADJSContext` / `WKWebView` для рендера рекламы.

Интерпретация — **статический code-signing public key от Google для JS, рендерящего рекламу AdMob**. Замена его локально позволяет запустить attacker-signed JS на пропатченном клиенте; не даёт подписывать payload'ы, которые примут другие клиенты.

## 2. Ключ обфускации селекторов GADKit

Место: литерал в call-site `sub_10072F710` — `"7a8f7h58"` (8 байт, ASCII).

```c
// sub_10072F710 — резолвер обфусцированного селектора (с кешем)
SEL sub_10072F710(const char *hex_obfuscated, SEL *cache) {
    if (*cache) return *cache;
    char *plain = sub_100730080("7a8f7h58", 8, hex_obfuscated, strlen(hex_obfuscated), /*mode=*/0);
    SEL s = sel_registerName(plain);
    free(plain);
    *cache = s;
    return s;
}
```

`sub_100730080(mode=0)` ведёт через `sub_100730140 → sub_1007307A8 → sub_100730144` — небольшой потоковый шифр на ключе `"7a8f7h58"`, декодирующий hex-шифротексты из кластера `0x103d9e7ea`..`0x103d9f5d4`.

Расшифрованные строки — **имена селекторов и классов** (напр. `shouldShowConsent:`), то есть hex-константы — **не** криптоключи, а обфусцированные Obj-C-метаданные. Слоты кеша `unk_104CCD2E8`, `unk_104CCD2F0`, `unk_104CCD2F8` и т.д. держат расшифрованные SEL/Class-указатели после первого вызова.

Идейный родственник — обфускация путей в anti-tamper, см. [../anti-tamper/obfuscation.ru.md](../anti-tamper/obfuscation.ru.md), на ключе `0xDEADBEEF`. Разные SDK, разные примитивы.

## 3. ZeptoLab GNS root CA (уже разобран)

См. [../game-context/#5-зашитый-root-ca-мультиплеер](../game-context/README.ru.md#5-зашитый-root-ca-мультиплеер).

```
ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIJrsoE4XUc5iaNVpACyh4fobLbwm02tOo6AIOtNygpuE ID18220590129359924542
```

Ed25519 public key, используется certstore'ом Valve GameNetworkingSockets как корень доверия для идентичностей game-server'ов. Согласованный шифр — только `AES-256-GCM`.

## 4. Seed'ы обфускации (не криптоключи)

| Seed | Локация | Где используется |
|---|---|---|
| `0xDEADBEEF` | compile-time константа в 3 декриптерах (`sub_101004EB0`, `sub_101004F68`, `sub_101005020`) | сканеры jailbreak-путей — см. [../anti-tamper/obfuscation.ru.md](../anti-tamper/obfuscation.ru.md) |
| `"7a8f7h58"` | литерал в call-site `0x10072F710` | GADKit (Google Ads) deobfuscator селекторов — §2 выше |
| `134775813` | compile-time (LCG-множитель Turbo Pascal/Delphi) | Вариант C anti-tamper декодеров |
| `0x0123456789abcdef` lookup tables | `0x103dc3ce8`, `0x103bc50d1`, `0x103c31fc1`, `0x103d15185` | hex-энкодинг / base64-скретч; **не секрет** |

## 5. Чего в бинаре НЕТ

- **Нет Firebase API-ключа**. Только строки-валидаторы формата (напр. `API_KEY doesn't match the expected format`). Реальные `GOOGLE_APP_ID`, `API_KEY` и номер проекта тянутся из `GoogleService-Info.plist` внутри bundle (здесь не разбирается).
- **Нет AIza…** Firebase/Google API-ключей по `.rodata`.
- **Нет `sk_live_…` / `sk_test_…` / `rk_…`** Stripe-подобных ключей.
- **Нет JWT (`eyJ…`)** в бинаре.
- **Нет AppsFlyer Dev Key / Adjust App Token / Amplitude Key.** Строки `appsflyer_id`, `mvsdk_apiKey`, `amplitude##lightning` — **имена event-полей или config-ключей**, не значения. Значения — из `Info.plist` либо из remote-config.
- **Нет зашитого HMAC-ключа**. Google Ads blob (см. §2.1 в [README.ru.md](README.ru.md)) использует свежий per-request HMAC-ключ из `SecRandomCopyBytes`.
- **Нет статического симметричного AES-ключа в коде самой игры**. Единственные длинные hex-константы (кластер `0x103d9e*`) — таблица обфусцированных имён GADKit — не ключи.
- **Нет встроенной TLS-цепочки** помимо RSA-3072 pubkey и Ed25519 root key выше.

## 6. Имена полей, которые выглядят как ключи

Это label'ы, не значения:

| Строка | Где | Что это |
|---|---|---|
| `API_KEY`, `GOOGLE_APP_ID`, `FIREBASE_ANALYTICS_CONFIGURATION` | Firebase | plist-ключи — значения читаются в runtime |
| `mvsdk_apiKey` | Mintegral | ключ словаря в SDK-конфиге |
| `appsflyer_id` | ZeptoLab meta-protocol | имя поля в `BEMetaProtocol` — значение приходит из AppsFlyer SDK в runtime |
| `shared_secret`, `secret_token`, `client_secret` | Google OIDC, BEMeta | имена полей protobuf/OAuth схем |
| `publisher_id` | Inneractive/Fyber | config-ключ |
| `X-Goog-Api-Key`, `X-Goog-Signature-SDK-1`, `X-API-KEY`, `Authorization` | HTTP-заголовки | значения собираются в runtime |

## 7. Итог

| Что | Ключ? | Комментарий |
|---|---|---|
| Google Ads SDK-Core **RSA-3072 pubkey** | ✔ настоящий asymmetric | якорь подписи — локальная замена подменяет подписанный JS только для *этого* клиента |
| GNS **Ed25519 root CA** | ✔ настоящий asymmetric | trust-якорь мультиплеера |
| GADKit **`"7a8f7h58"`** | ✔ obfuscation key | Прячет имена селекторов, не защита |
| Anti-tamper **`0xDEADBEEF`** seed | ✔ obfuscation seed | Обфускация списка jailbreak-путей |
| Всё остальное, помеченное `_key` / `_secret` | ✘ field names | Значения приходят в runtime |

Двух реально зашитых asymmetric-ключа в бинаре — оба **публичные** (RSA-3072 для якоря подписи Google AdMob SDK Core, Ed25519 для ZeptoLab GNS certstore). Долгоживущих **симметричных** ключей, приватных ключей или bearer-токенов в бинаре нет.
