Assumptions: Prior B state is authentic and reachable. The adapter supplies the exact 256-byte input and sufficient execution budget.

State layout: Four little-endian u64 fields at offsets 0, 8, 16, 24: count, sum, minimum, maximum. Registers r1–r4 hold these fields; r5 holds frame count; r0 remains zero. No scratch storage.

Empirical predictions: N=47, W=1805, successful execution spends 1145−8m steps. Invalid count or nonzero padding traps 37 before aggregation. Genuine aggregate overflow traps 33. The final value is extracted by an eight-byte load at offset 245 followed by a 32-bit right shift, avoiding an out-of-bounds access.

Risks: Manual encoding and instruction accounting are unverified. No execution or testing performed.

BEGIN
a743521a 1 1 0 47 256 32 0
1 8 0 0 32
4 5 8 0 0
1 10 0 0 56
33 0 5 10 0
35 0 0 0 0
1 7 0 0 4
1 9 0 0 1
18 6 5 7 0
16 6 6 8 0
16 6 6 9 0
1 10 0 0 256
17 11 10 6 0
51 0 11 0 223
4 10 6 0 0
32 0 10 0 0
35 0 0 0 0
16 6 6 9 0
50 1 0 0 0
5 1 0 0 0
1 6 0 0 8
5 2 6 0 0
1 6 0 0 16
5 3 6 0 0
1 6 0 0 24
5 4 6 0 0
1 6 0 0 29
51 0 5 0 55
5 12 6 0 0
25 12 12 8 0
32 0 1 0 0
34 3 12 0 0
33 0 12 3 0
34 3 12 0 0
33 0 4 12 0
34 4 12 0 0
16 1 1 9 0
16 2 2 12 0
16 6 6 7 0
50 1 0 0 0
69 1 0 0 0
1 6 0 0 8
69 2 6 0 0
1 6 0 0 16
69 3 6 0 0
1 6 0 0 24
69 4 6 0 0
0 5 0 0 0
END