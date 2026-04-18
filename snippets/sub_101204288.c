// 0x101204288 — scans for 3 "research-tool" paths: frida-server + sshd x2.
// Stops and latches byte_104D05CF0=1 on first hit.
void sub_101204288() {
    struct stat v9;
    // decrypt 3 paths into byte_104D05A96, byte_104D05AA5, byte_104D05AC0
    // -> "/usr/sbin/frida-server", "/usr/bin/sshd", "/usr/sbin/sshd"

    for (int v7 = 0; v7 != 24; v7 += 8) {
        const char *v8 = *(const char **)((char *)&off_1045FFBB0 + v7);
        if (stat(v8, &v9)) {
            // stat returned non-zero -> fallback to raw stat$NOCANCEL syscall
            if (syscall(188, v8, &v9)) continue;
        }
        byte_104D05CF0 = 1;
        return;
    }
}
