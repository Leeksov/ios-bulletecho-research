# SSL Pinning

*Русская версия: [README.ru.md](README.ru.md).*

## TL;DR

| Subsystem | Handler | Pinning? |
|---|---|---|
| **Game's main HTTPS** (`ZFIosHttpDelegate`) | `0x103749784` | ❌ None. Trust anything when `_ignoreSslErrors`, else default. |
| **Chartboost** (`CHBAFSecurityPolicy`) | `0x10053c170` | ✅ AFNetworking-style pinning (Cert or PublicKey). |
| **Mintegral** (`MTGAFSecurityPolicy` + `MTGCustomSecurityPolicy`) | `0x100f1b038` / `0x100f044c4` | ✅ AFNetworking port, with DNS→IP override. |
| **Firebase/Google** (`GULNetworkURLSession`, `GTMSessionFetcher`) | `0x1018833c4` / `0x1019de8f0` | Standard system trust; relies on NSURLSession default (no explicit pinning). |
| **Pangle/TikTok** (`PAGActionWorker`, `PAGURLSessionDelegateObject`) | `0x100fed330` / `0x101191118` | System trust. |

## 1. Main game traffic — `ZFIosHttpDelegate` (Zepto/ZFramework)

```objc
// -[ZFIosHttpDelegate URLSession:task:didReceiveChallenge:completionHandler:]
ps  = [challenge protectionSpace];
if ([ps.authenticationMethod isEqualToString:NSURLAuthenticationMethodServerTrust]
    && ps.serverTrust != nil
    && self->_ignoreSslErrors)           // ← toggle
{
    NSURLCredential *c = [NSURLCredential credentialForTrust:ps.serverTrust];
    completionHandler(NSURLSessionAuthChallengeUseCredential, c);
} else {
    completionHandler(NSURLSessionAuthChallengePerformDefaultHandling, nil);
}
```

- **No pinning** — no certificate comparison, no public-key comparison, no domain check beyond the default.
- `_ignoreSslErrors` flips the delegate into *accept-any-cert* mode. This looks like a dev/QA toggle left in release. If it's reachable via config, MITM is trivial.
- Otherwise, security degrades to whatever the system trust store + ATS policy allows. ATS is declared via `Info.plist`, which we haven't parsed here — worth checking for `NSAllowsArbitraryLoads`.

## 2. Chartboost SDK — `CHBAFSecurityPolicy`

Full AFNetworking port (function size `0x6b8`). Mode encoded as `NSUInteger SSLPinningMode`:

| Value | Meaning |
|---|---|
| `0` | `AFSSLPinningModeNone` — trust evaluation only |
| `1` | `AFSSLPinningModePublicKey` |
| `2` | `AFSSLPinningModeCertificate` |

### Mode = 1 (PublicKey)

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

Accepts if any public key in the *server* chain matches any entry in `pinnedPublicKeys`.

### Mode = 2 (Certificate)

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

Anchors the server chain **only to pinned certs** and then re-verifies that a pinned cert actually appears in the evaluated chain (defense against rogue anchor acceptance). Iterates in reverse (leaf-first).

### Fallback path

If `SSLPinningMode == 0`:
- `allowInvalidCertificates` → unconditional accept.
- Else → `SecTrustEvaluate`, accept on `Proceed` or `Unspecified`.

The initial precondition `!allowInvalidCertificates || !validatesDomainName || SSLPinningMode != 0` logs a bundle-misconfiguration warning (string at `0x10053c778` — the canonical AFNetworking message: *"In order to validate a domain name for self signed certificates, you MUST use pinning."*).

## 3. Mintegral — `MTGAFSecurityPolicy` and `MTGCustomSecurityPolicy`

`MTGAFSecurityPolicy` (`0x100f1b038`, size `0x6a4`) is a near-identical clone of the Chartboost policy (both are AFNetworking 3.x ports) — same three modes, same anchor-then-verify pattern.

`MTGCustomSecurityPolicy` (`0x100f044c4`) wraps MTGAF to support Mintegral's DNS/IP-substitution feature:

```objc
// -[MTGCustomSecurityPolicy evaluateServerTrust:forDomain:]
if ([self.dnsIPMapingDoamin.allKeys containsObject:domain]) {
    mapped = self.dnsIPMapingDoamin[domain];      // original domain when connection is to an IP
    return [super evaluateServerTrust:trust forDomain:mapped];
}
return [super evaluateServerTrust:trust forDomain:domain];
```

The `Doamin` typo in the selector is from the Mintegral SDK source. Purpose: Mintegral resolves DNS client-side then connects directly to the IP; the pinning check still needs the *original hostname* for SAN validation.

## 4. Google / Pangle delegates

`GTMSessionFetcher`, `GULNetworkURLSession`, `PAGActionWorker`, `PAGURLSessionDelegateObject` all implement `URLSession:task:didReceiveChallenge:completionHandler:` but do not apply pinning — they fall back to NSURLSession defaults. Pangle does expose a `+[GADNetwork enableRadioAccessTechnologyChecking]` but that's unrelated.

## Consequences for MITM / observation

- Pointing the device's HTTPS proxy at Charles/Proxyman with the Charles root trusted captures **all primary-game traffic** (no pinning) and **Google/Pangle ad traffic** (system trust).
- Chartboost and Mintegral traffic will fail under a Charles CA — neither bundle's CA matches their pinned certs/keys. Bypass requires replacing the pinned set (patch the `pinnedCertificates` accessor or swap the policy), or disabling the policy call with e.g. `-[...evaluateServerTrust:forDomain:]` → always return `YES`.
- The `_ignoreSslErrors` flag on `ZFIosHttpDelegate` is the most interesting target — if the game config surfaces it server-side, an attacker who controls config can force the client to accept arbitrary certs with zero patching.
