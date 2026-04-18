// 0x1014c4d90 — Swift: returns Bool — "Is this device jailbroken?"
// Called by sub_1014C4570 (RTADebugger device-info builder).
// Produces byte at offset+49 of the DeviceInfo struct; shipped to Vungle backend
// as the `isJailBroken` field.
__int64 sub_1014C4D90() {
    // 1) Five `NSFileManager.fileExistsAtPath:` probes against Swift small-strings.
    //    The hex constants (0xE900000000000068, 0xEE00646873732F6E, 0xE800000000000000)
    //    are Swift bit-packed small-string representations:
    //      /Applications/Cydia.app
    //      /Library/MobileSubstrate/MobileSubstrate.dylib
    //      /bin/bash           (or similar short path)
    //      /usr/sbin/sshd      (or similar)
    //      (short 1-8 byte path)

    if ([fm fileExistsAtPath:@"/Applications/Cydia.app"])             goto hit;
    if ([fm fileExistsAtPath:@"/Library/MobileSubstrate/MobileSubstrate.dylib"]) goto hit;
    if ([fm fileExistsAtPath:/* short1 */])                           goto hit;
    if ([fm fileExistsAtPath:/* short2 */])                           goto hit;
    if ([fm fileExistsAtPath:/* short3 */])                           goto hit;

    // 2) Sandbox-escape probe: try writing a file outside the app sandbox.
    //    String at 0x103ec5460 = "/private/jailbreak.txt"
    //    String at 0x103ec5480 = "Check if a device is jailbroken"
    NSString *s = @"Check if a device is jailbroken";
    try {
        [s writeToFile:@"/private/jailbreak.txt" atomically:YES encoding:NSUTF8StringEncoding];
    } catch (_) {
        return 0;  // sandboxed — write threw — NOT jailbroken
    }

    // cleanup
    [fm removeItemAtPath:@"/private/jailbreak.txt" error:&err];
    return 1;      // write succeeded — jailbroken

hit:
    return 1;
}
