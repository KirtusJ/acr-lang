/* Optional measurement fixture. No part of either application depends on it. */
typedef unsigned long long word;
typedef unsigned int status;
typedef status (*operation)(word, word, word, word *);

status claim_c(word units, word cap, word unused, word *cell) {
    (void)unused;
    word old = __atomic_load_n(cell, __ATOMIC_RELAXED);
    word next = old + units;
    if (next < old) return 33;
    if (next > cap) return 37;
    return __atomic_compare_exchange_n(cell, &old, next, 0,
        __ATOMIC_SEQ_CST, __ATOMIC_RELAXED) ? 0 : 39;
}

status pass(word units, word cap, word unused, word *cell) {
    (void)units; (void)cap; (void)unused; (void)cell;
    return 0;
}

status repeat(operation fn, unsigned int count, word cap, word *cell) {
    status failures = 0;
    for (unsigned int i = 0; i < count; ++i)
        failures |= fn(1, cap, 0, cell);
    return failures;
}
