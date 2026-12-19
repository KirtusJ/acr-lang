/* Audit-only comparator. Compiled for a bare target and interpreted by an
   emulator for instruction counts. Never run natively by the audit.
   Same checksum as library/lib/crc32.emp: reflected 0xEDB88320, continued. */
typedef unsigned int u32;
typedef unsigned long long u64;

u32 crc_bitwise(u32 crc, const unsigned char *p, u64 n) {
    crc = ~crc;
    for (u64 i = 0; i < n; i++) {
        crc ^= p[i];
        for (int k = 0; k < 8; k++)
            crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
    }
    return ~crc;
}

static const u32 nibble[16] = {
    0x00000000u, 0x1DB71064u, 0x3B6E20C8u, 0x26D930ACu, 0x76DC4190u, 0x6B6B51F4u,
    0x4DB26158u, 0x5005713Cu, 0xEDB88320u, 0xF00F9344u, 0xD6D6A3E8u, 0xCB61B38Cu,
    0x9B64C2B0u, 0x86D3D2D4u, 0xA00AE278u, 0xBDBDF21Cu};

u32 crc_nibble(u32 crc, const unsigned char *p, u64 n) {
    crc = ~crc;
    for (u64 i = 0; i < n; i++) {
        crc ^= p[i];
        crc = (crc >> 4) ^ nibble[crc & 15u];
        crc = (crc >> 4) ^ nibble[crc & 15u];
    }
    return ~crc;
}
