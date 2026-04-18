// 0x1012043EC — scans 17 jailbreak-asset paths (paths.md has the full list).
// Uses `access()` as the primary probe and `syscall(33, …)` (= access$NOCANCEL)
// as the libc-hook-resistant fallback.
void sub_1012043EC() {
    // 17 decryption calls — see paths.md, each ungated by an atomic flag so
    // each buffer is populated once per process lifetime.

    for (int v35 = 0; v35 != 136; v35 += 8) {
        const char *v36 = *(const char **)((char *)&off_1045FFBF0 + v35);
        if (access(v36, F_OK)) {
            // primary access() failed; try raw syscall to bypass libc hooks.
            if (syscall(33, v36, 0)) continue;
        }
        byte_104D05CF1 = 1;
        return;
    }
}
