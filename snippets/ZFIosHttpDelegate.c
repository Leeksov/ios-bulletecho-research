// 0x103749784 — NSURLSessionDelegate for the main game's HTTPS traffic.
// Not pinned.
void -[ZFIosHttpDelegate URLSession:task:didReceiveChallenge:completionHandler:](
    ZFIosHttpDelegate *self, SEL _cmd,
    NSURLSession *session, NSURLSessionTask *task,
    NSURLAuthenticationChallenge *challenge,
    void (^completion)(NSURLSessionAuthChallengeDisposition, NSURLCredential *))
{
    NSURLProtectionSpace *ps = [challenge protectionSpace];
    NSString *method = [ps authenticationMethod];

    if ([method isEqualToString:NSURLAuthenticationMethodServerTrust]
        && [ps serverTrust] != NULL
        && self->_ignoreSslErrors)
    {
        // DANGER: dev/QA toggle that accepts *any* server cert.
        NSURLCredential *c = [NSURLCredential credentialForTrust:[ps serverTrust]];
        completion(NSURLSessionAuthChallengeUseCredential, c);
    } else {
        // No pinning. Defer to system default trust evaluation.
        completion(NSURLSessionAuthChallengePerformDefaultHandling, nil);
    }
}
