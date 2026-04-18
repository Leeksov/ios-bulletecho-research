// 0x1011FB6D8 — symlink + presence probe for rootless-jailbreak markers.
// String decryption call sites:
//   (A, 0x103BE4370, 21) -> "/Library/TweakInject"
//   (A, 0x103BE4390, 24) -> "/Applications/Cydia.app"
//   (C, 0x103BE43B0, 47) -> "/Library/MobileSubstrate/MobileSubstrate.dylib"
bool sub_1011FB6D8() {
    struct stat v7;

    // Decrypt-once-on-demand guards (elided) around each path buffer.

    // 1) Is /Library/TweakInject present AND is it a symlink?
    //    On Substitute / ElleKit rootless, TweakInject is a symlink to /var/jb/...
    sub_1011FD4F0(&v7);  // inlined lstat of path #1 (TweakInject)
    if (sub_10121B500(573)                       // some syscall wrapper
        || (v7.st_mode & S_IFMT) != S_IFLNK) {
        // not a symlink -> continue

        // 2) stat(/Applications/Cydia.app)
        if (stat(byte_104D04B80, &v7)) {
            // Cydia missing — try MobileSubstrate.dylib.
            if (stat(byte_104D04BA0, &v7)) {
                // also missing — fall back past libc via raw open().
                if (syscall(5, byte_104D04BA0, 0) < 1) {  // open$NOCANCEL
                    // open failed too — final fallback: raw access().
                    return access(byte_104D04B80, R_OK) == 0;
                }
                sub_10121B500(239);  // bookkeeping
            }
        }
    }
    return true;
}
