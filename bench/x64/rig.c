/* Freestanding C comparison and the one caller shared by both DLLs. */
typedef unsigned int u32;
typedef unsigned long long u64;

u32 credit(u64 balance, u64 increment, u64 cap, u64 *out) {
    if (balance > cap)
        return 37;
    u64 room = cap - balance;
    *out = balance + (increment < room ? increment : room);
    return 0;
}

u32 reserve(u64 mask, u64 unused1, u64 unused2, u64 *out) {
    (void)unused1;
    (void)unused2;
    *out = mask & (mask - 1);  /* Unsigned wrap also gives zero for mask == 0. */
    return 0;
}

u32 sum(u64 a, u64 b, u64 c, u64 *out) {
    u64 ab = a + b;
    if (ab < a || ab + c < ab)
        return 33;
    *out = ab + c;
    return 0;
}

typedef struct {
    u64 a, b, c, value;
    u32 status, guard;
} row;

typedef u32 (*leaf)(u64, u64, u64, u64 *);
typedef int (*counter)(long long *);  /* QueryPerformanceCounter */

u64 batch(counter now, leaf fn, row *data, u32 count, u32 passes) {
    long long start, end;
    if (!now(&start))
        return 0;
    for (u32 p = 0; p < passes; ++p) {
        for (u32 i = 0; i < count; ++i) {
            row *r = &data[i];
            r->status = fn(r->a, r->b, r->c, &r->value);
        }
    }
    if (!now(&end) || end <= start)
        return 0;
    return end - start;
}
