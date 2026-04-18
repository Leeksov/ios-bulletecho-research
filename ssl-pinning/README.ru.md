# SSL Pinning

*English: see [README.md](README.md).*

## Коротко

| Подсистема | Обработчик | Есть пиннинг? |
|---|---|---|
| **Основной HTTPS игры** (`ZFIosHttpDelegate`) | `0x103749784` | ❌ Нет. Любой серверу доверяет при `_ignoreSslErrors`, иначе — default. |
| **Chartboost** (`CHBAFSecurityPolicy`) | `0x10053c170` | ✅ AFNetworking-style pinning (Cert или PublicKey). |
| **Mintegral** (`MTGAFSecurityPolicy` + `MTGCustomSecurityPolicy`) | `0x100f1b038` / `0x100f044c4` | ✅ Порт AFNetworking с DNS→IP override. |
| **Firebase/Google** (`GULNetworkURLSession`, `GTMSessionFetcher`) | `0x1018833c4` / `0x1019de8f0` | Системный trust; NSURLSession default (без явного пиннинга). |
| **Pangle/TikTok** (`PAGActionWorker`, `PAGURLSessionDelegateObject`) | `0x100fed330` / `0x101191118` | Системный trust. |

## 1. Основной трафик игры — `ZFIosHttpDelegate` (Zepto/ZFramework)

```objc
// -[ZFIosHttpDelegate URLSession:task:didReceiveChallenge:completionHandler:]
ps  = [challenge protectionSpace];
if ([ps.authenticationMethod isEqualToString:NSURLAuthenticationMethodServerTrust]
    && ps.serverTrust != nil
    && self->_ignoreSslErrors)           // ← переключатель
{
    NSURLCredential *c = [NSURLCredential credentialForTrust:ps.serverTrust];
    completionHandler(NSURLSessionAuthChallengeUseCredential, c);
} else {
    completionHandler(NSURLSessionAuthChallengePerformDefaultHandling, nil);
}
```

- **Пиннинга нет** — никакого сравнения сертов, публичных ключей, дополнительной проверки домена поверх default.
- `_ignoreSslErrors` переводит делегата в режим "принять любой серт". Похоже на dev/QA-тогл, забытый в релизе. Если он достижим через config — MITM тривиален.
- Иначе защита падает до уровня системного trust-store + ATS. ATS декларируется в `Info.plist` (здесь не парсили) — стоит проверить наличие `NSAllowsArbitraryLoads`.

## 2. Chartboost SDK — `CHBAFSecurityPolicy`

Полный порт AFNetworking (размер функции `0x6b8`). Режим — `NSUInteger SSLPinningMode`:

| Значение | Смысл |
|---|---|
| `0` | `AFSSLPinningModeNone` — только trust evaluation |
| `1` | `AFSSLPinningModePublicKey` |
| `2` | `AFSSLPinningModeCertificate` |

### Режим 1 (PublicKey)

```
policy = SecPolicyCreateBasicX509()
for i in [0, SecTrustGetCertificateCount(trust)):
    SecTrustCreateWithCertificates(cert[i], policy, &subTrust)
    SecTrustEvaluate(subTrust, &_)
    keys.append(SecTrustCopyPublicKey(subTrust))
for k in keys:
    for pinned in self.pinnedPublicKeys:
        if [k isEqual: pinned] -> accepted
```

Пропускает, если хоть один публичный ключ из *серверной* цепочки совпал с каким-либо из `pinnedPublicKeys`.

### Режим 2 (Certificate)

```
for pinnedData in self.pinnedCertificates:
    anchor.append(SecCertificateCreateWithData(0, pinnedData))
SecTrustSetAnchorCertificates(trust, anchor)
SecTrustEvaluate(trust, &r)
if r in {kSecTrustResultProceed, kSecTrustResultUnspecified}:
    serverCerts = [SecCertificateCopyData(SecTrustGetCertificateAtIndex(trust, i)) for i in ...]
    for c in reversed(serverCerts):
        if c in self.pinnedCertificates -> accepted
```

Якорит trust **только к пин-нутым сертам**, потом пересверяет, что пин-серт действительно есть в evaluated-цепочке (защита от "подменили anchor → довериться"). Обход цепочки идёт с leaf-а.

### Фоллбек

Если `SSLPinningMode == 0`:
- `allowInvalidCertificates` → безусловный accept.
- Иначе → `SecTrustEvaluate`, accept на `Proceed` или `Unspecified`.

Начальный precondition `!allowInvalidCertificates || !validatesDomainName || SSLPinningMode != 0` логирует warning о неверной конфигурации (строка на `0x10053c778` — канонический AFNetworking-текст: *"In order to validate a domain name for self signed certificates, you MUST use pinning."*).

## 3. Mintegral — `MTGAFSecurityPolicy` и `MTGCustomSecurityPolicy`

`MTGAFSecurityPolicy` (`0x100f1b038`, размер `0x6a4`) — почти идентичный клон Chartboost-политики (оба — порты AFNetworking 3.x), те же три режима, тот же anchor-then-verify.

`MTGCustomSecurityPolicy` (`0x100f044c4`) оборачивает MTGAF для поддержки DNS/IP-substitution'а в Mintegral:

```objc
// -[MTGCustomSecurityPolicy evaluateServerTrust:forDomain:]
if ([self.dnsIPMapingDoamin.allKeys containsObject:domain]) {
    mapped = self.dnsIPMapingDoamin[domain];      // оригинальный домен, когда коннект по IP
    return [super evaluateServerTrust:trust forDomain:mapped];
}
return [super evaluateServerTrust:trust forDomain:domain];
```

Опечатка `Doamin` в селекторе — из оригинального SDK Mintegral. Смысл: Mintegral резолвит DNS на клиенте и ходит напрямую по IP; пиннинг-проверка всё равно требует *исходное имя хоста* для SAN-валидации.

## 4. Google / Pangle делегаты

`GTMSessionFetcher`, `GULNetworkURLSession`, `PAGActionWorker`, `PAGURLSessionDelegateObject` реализуют `URLSession:task:didReceiveChallenge:completionHandler:`, но пиннинг не применяют — фоллбечатся на NSURLSession-default. У Pangle есть `+[GADNetwork enableRadioAccessTechnologyChecking]`, но это к делу не относится.

## Последствия для MITM / наблюдения

- Прокси через Charles/Proxyman с доверенным Charles-root ловит **весь основной трафик игры** (пиннинга нет) и **Google/Pangle ad-трафик** (системный trust).
- Chartboost и Mintegral под Charles CA упадут — CA Charles не совпадает с пинами. Обход — либо подменить `pinnedCertificates` (пропатчить аксессор или подменить саму policy), либо выключить policy-вызов, напр. `-[...evaluateServerTrust:forDomain:]` → всегда `YES`.
- Флаг `_ignoreSslErrors` на `ZFIosHttpDelegate` — самая интересная цель. Если игра поднимает его с сервера (из config'а), то атакующий, контролирующий config, заставляет клиент принять произвольные серты без патчей.
