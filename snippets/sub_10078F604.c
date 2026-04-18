// 0x10078F604 — Google Ads "blob encryption": RSA-1024 public-key wrap of a
// fresh AES key, AES-CBC/ECB-PKCS7 over the plaintext, HMAC over (iv|ct).
// Output is framed and base64-encoded.
SecKey *sub_10078F604(NSString *plaintext) {
    if (plaintext.length == 0) return nil;

    // Pull RSA pubkey + 5-byte key-ID from remote config.
    NSString *pub_b64     = [[GADSettings sharedInstance] stringForKey:@"blob_k"];
    NSString *pubHash_b64 = [[GADSettings sharedInstance] stringForKey:@"blob_kb"];
    if (pub_b64.length == 0 || pubHash_b64.length == 0) return nil;

    NSData *pubHash = base64_decode(pubHash_b64);
    if (pubHash.length != 5) return nil;   // key-ID, exact 5 bytes

    // Fresh key, IV, HMAC key per request.
    uint8_t key[16], iv[16], macKey[16];
    if (SecRandomCopyBytes(kSecRandomDefault, 16, key)    != 0) return nil;
    if (SecRandomCopyBytes(kSecRandomDefault, 16, iv)     != 0) return nil;
    if (SecRandomCopyBytes(kSecRandomDefault, 16, macKey) != 0) return nil;

    NSData *keyData    = [NSData dataWithBytes:key    length:16];
    NSData *macKeyData = [NSData dataWithBytes:macKey length:16];

    // 1) AES-128-PKCS7 over utf8(plaintext)
    NSData *pt = [plaintext dataUsingEncoding:NSUTF8StringEncoding];
    NSMutableData *ct = [NSMutableData dataWithCapacity:pt.length + 16];
    size_t ct_len = 0;
    if (CCCrypt(kCCEncrypt, kCCAlgorithmAES128, kCCOptionPKCS7Padding,
                key, 16, iv, pt.bytes, pt.length,
                ct.mutableBytes, pt.length + 16, &ct_len) != kCCSuccess)
        return nil;
    [ct setLength:ct_len];

    // 2) HMAC macKey over (wrap_data)   -- sub_10078FC0C wraps keyData with macKey
    //    sub_10078FD4C is CCHmac/Init/Update/Final over the ct buffer.
    NSMutableData *ivCt = [NSMutableData new];
    [ivCt appendData:/*HMAC-wrap-of-keyData*/ sub_10078FC0C(keyData, macKeyData)];
    [ivCt appendBytes:iv length:16];
    [ivCt appendBytes:ct.mutableBytes length:ct_len];
    sub_10078FD4C(ivCt, macKeyData);  // appends HMAC tag

    // 3) RSA-1024 wrap of (extended) keyData
    NSData *pubDer = base64_decode(pub_b64);
    NSDictionary *attrs = @{
        (__bridge id)kSecAttrKeyClass:  (__bridge id)kSecAttrKeyClassPublic,
        (__bridge id)kSecAttrKeyType:   (__bridge id)kSecAttrKeyTypeRSA,
        (__bridge id)kSecAttrKeySizeInBits: @1024,
    };
    CFErrorRef err = nil;
    SecKeyRef pub = SecKeyCreateWithData((CFDataRef)pubDer, (CFDictionaryRef)attrs, &err);
    if (!pub) return nil;

    NSData *rsaIn  = sub_10078FE34(keyData, macKeyData);
    CFDataRef rsaCt = SecKeyCreateEncryptedData(pub, (SecKeyAlgorithm)-1, (CFDataRef)rsaIn, &err);
    CFRelease(pub);
    if (!rsaCt || err) return nil;

    // 4) framing:  pubHash(5) | RSA(keyData) | iv(16) | HMAC(..) | ct
    NSMutableData *out = [NSMutableData new];
    [out appendBytes:pubHash.bytes length:pubHash.length];
    [out appendData:(__bridge NSData *)rsaCt];
    [out appendData:ivCt];

    NSString *b64 = base64_encode(out);
    return (SecKey *)[b64 stringByReplacingOccurrencesOfString:@"=" withString:@""];
}
