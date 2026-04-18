// 0x10053c170 — Chartboost port of AFSecurityPolicy.evaluateServerTrust:forDomain:
// Three SSLPinningMode values: 0=None, 1=PublicKey, 2=Certificate.
// Truncated for readability; full original is 0x6B8 bytes.
BOOL -[CHBAFSecurityPolicy evaluateServerTrust:(SecTrustRef)trust forDomain:(NSString *)domain]
{
    // Precondition: reject self-signed use without pinning.
    if (!domain
        || !self.allowInvalidCertificates
        || !self.validatesDomainName
        || (self.SSLPinningMode != 0 && self.pinnedCertificates.count != 0))
    {
        // Build policy: SSL w/ domain if requested, else BasicX509.
        SecPolicyRef p = self.validatesDomainName
                       ? SecPolicyCreateSSL(true, (__bridge CFStringRef)domain)
                       : SecPolicyCreateBasicX509();
        SecTrustSetPolicies(trust, (__bridge CFArrayRef)@[ (__bridge id)p ]);

        switch (self.SSLPinningMode) {
        case AFSSLPinningModeNone:
            if (self.allowInvalidCertificates) return YES;
            SecTrustResultType r;
            return SecTrustEvaluate(trust, &r) == errSecSuccess
                   && (r == kSecTrustResultUnspecified || r == kSecTrustResultProceed);

        case AFSSLPinningModePublicKey: {
            SecTrustResultType r;
            if (SecTrustEvaluate(trust, &r) != errSecSuccess
                || (r != kSecTrustResultProceed && r != kSecTrustResultUnspecified
                    && !self.allowInvalidCertificates))
                return NO;

            // Collect server-chain public keys.
            NSMutableArray *keys = [NSMutableArray array];
            SecPolicyRef basic = SecPolicyCreateBasicX509();
            CFIndex n = SecTrustGetCertificateCount(trust);
            for (CFIndex i = 0; i < n; i++) {
                SecCertificateRef c = SecTrustGetCertificateAtIndex(trust, i);
                SecTrustRef sub;
                if (SecTrustCreateWithCertificates((CFArrayRef)@[(__bridge id)c], basic, &sub) == 0 &&
                    SecTrustEvaluate(sub, &r) == 0)
                {
                    [keys addObject:(__bridge id)SecTrustCopyPublicKey(sub)];
                }
                if (sub) CFRelease(sub);
            }
            CFRelease(basic);

            // Any server-chain public key matches any pinned?
            for (id k in keys)
                for (id p in self.pinnedPublicKeys)
                    if ([k isEqual:p]) return YES;
            return NO;
        }

        case AFSSLPinningModeCertificate: {
            // Anchor only to pinned certificates, re-evaluate.
            NSMutableArray *anchors = [NSMutableArray array];
            for (NSData *d in self.pinnedCertificates)
                [anchors addObject:(__bridge id)SecCertificateCreateWithData(0, (CFDataRef)d)];
            SecTrustSetAnchorCertificates(trust, (CFArrayRef)anchors);

            SecTrustResultType r;
            if (SecTrustEvaluate(trust, &r) != errSecSuccess
                || (r != kSecTrustResultProceed && r != kSecTrustResultUnspecified))
                return NO;

            // Second check: a pinned cert must appear in the evaluated server chain (leaf-first).
            CFIndex n = SecTrustGetCertificateCount(trust);
            for (CFIndex i = n; i-- > 0; ) {
                SecCertificateRef c = SecTrustGetCertificateAtIndex(trust, i);
                CFDataRef d = SecCertificateCopyData(c);
                if ([self.pinnedCertificates containsObject:(__bridge NSData *)d]) return YES;
            }
            return NO;
        }
        }
    }
    CHBLogWithFlag(4, @"Certificate evaluation failed. In order to validate a domain name for "
                       "self signed certificates, you MUST use pinning.");
    return NO;
}
