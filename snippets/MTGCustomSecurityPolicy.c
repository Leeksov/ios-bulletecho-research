// 0x100f044c4 — Mintegral wrapper: swap domain->IP-mapped host before
// delegating to the AFNetworking-style pinning policy.
// The `Doamin` typo is in the Mintegral SDK itself.
bool -[MTGCustomSecurityPolicy evaluateServerTrust:forDomain:](
    MTGCustomSecurityPolicy *self, SEL _cmd,
    SecTrustRef trust, NSString *domain)
{
    MTGThreadSafeDictionary *map = [self dnsIPMapingDoamin];
    if ([[map allKeys] containsObject:domain]) {
        id maybeMappedHost = [map objectForKey:domain];
        if ([maybeMappedHost isKindOfClass:[NSString class]]) {
            // connection was made to an IP; evaluate pinning using the
            // original hostname for SAN matching.
            return [super evaluateServerTrust:trust forDomain:maybeMappedHost];
        }
    }
    return [super evaluateServerTrust:trust forDomain:domain];
}
