// 0x1011FE1E8 — Obj-C method swizzle / injected-dylib hook detector.
// Input: class name (`a1`). Optional flag `a2` toggles symbol-prefix matching.
// Output: NSDictionary *{ className: [suspicious SELs] } or nil.
NSDictionary *sub_1011FE1E8(const char *classNameC, int mode)
{
    NSMutableArray *bad = [NSMutableArray array];      // suspicious methods
    NSMutableArray *ok  = [NSMutableArray array];      // seen-and-clean (cache)
    NSString *bundlePath = [[NSBundle mainBundle] bundlePath];

    unsigned int n = 0;
    Class cls = objc_getClass(classNameC);
    Method *ml = class_copyMethodList(cls, &n);
    if (!ml) return nil;

    for (unsigned int i = n; i-- > 0; ) {
        Method m  = ml[i];
        NSString *sel = NSStringFromSelector(method_getName(m));
        if (sel.length == 0) continue;

        Dl_info info;
        if (dladdr(method_getImplementation(m), &info) < 1) {
            [bad addObject:sel];
            continue;
        }

        // 1) Symbol-name contains a (decrypted-on-demand) tweak marker
        //    — probable candidates: "_logos_method" / "MSHookMessageEx" / "_ZN*Hook*"
        if (info.dli_sname && strcasestr(info.dli_sname, DECRYPT(/*11b*/)))
            continue;  // silently skip helper/Swift symbols

        // 2) Dylib path contains the injected-tweak directory marker
        //    — probable candidate: "/Library/MobileSubstrate/"
        if (info.dli_fname && strcasestr(info.dli_fname, DECRYPT(/*26b*/))) {
            [bad addObject:sel];
            continue;
        }

        // 3) Resolver path not under the app bundle → method implementation
        //    lives in an injected dylib
        if (info.dli_fname && bundlePath.length
            && !strcasestr(info.dli_fname, bundlePath.UTF8String))
        {
            // optional: demangled-symbol parse of "+[Class method]" / "-[Class method]"
            // to pair originator vs override; else unconditionally suspicious.
            [bad addObject:sel];
            continue;
        }

        [ok addObject:sel];
    }

    free(ml);
    return bad.count ? @{ @(classNameC): bad } : nil;
}
