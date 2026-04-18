// 0x100FC43A8 — resolve a runtime address to its owning dyld image by walking
// LC_SEGMENT / LC_SEGMENT_64 across every loaded image. Supports all four
// Mach-O magic variants.
int sub_100FC43A8(uintptr_t addr, struct img_out *out) {
    out->name = NULL; out->hdr = NULL;
    uint32_t n = _dyld_image_count();
    for (uint32_t i = 0; i < n; i++) {
        const struct mach_header *h = _dyld_get_image_header(i);
        if (!h) continue;

        intptr_t slide = _dyld_get_image_vmaddr_slide(i);
        uintptr_t vm   = addr - slide;

        // skip to load commands — sizeof(mach_header_64) vs mach_header
        const uint32_t *lc;
        switch (h->magic) {
            case MH_MAGIC_64:  case MH_CIGAM_64: lc = (const uint32_t *)(h + 1); break;
            case MH_MAGIC:     case MH_CIGAM:    /* 32-bit layout */
                lc = (const uint32_t *)((char*)h + sizeof(struct mach_header));  break;
            default: continue;
        }

        for (uint32_t k = 0, m = h->ncmds; k < m; k++) {
            uint32_t cmd = lc[0], sz = lc[1];
            if (cmd == LC_SEGMENT_64) {
                uint64_t vmaddr = ((const uint64_t*)lc)[3];
                uint64_t vmsize = ((const uint64_t*)lc)[4];
                if (vm >= vmaddr && vm < vmaddr + vmsize) goto hit;
            } else if (cmd == LC_SEGMENT) {
                uint32_t vmaddr = lc[6], vmsize = lc[7];
                if (vm >= vmaddr && vm < (uint64_t)vmaddr + vmsize) goto hit;
            }
            lc = (const uint32_t *)((char *)lc + sz);
        }
        continue;
    hit:
        out->name = _dyld_get_image_name(i);
        out->hdr  = h;
        return 1;
    }
    return 0;
}
