# Emperor Mathematics

Emperor Mathematics provides numerical programs that run on [Emperor Core](../spec/README.md). This module uses the same instructions, validation and error rules as other programs. Its contracts describe mathematical values and numerical choices. The [review procedures](../spec/scope.md) are separate.

Use [round32.emp](round32.md) when the final result must be a nearest-even binary32 value. Keep the whole integer state between blocks.

## Exact dot product of finite binary32 inputs

[dot32.emp](dot32.emp) accumulates a sequence of products into an integer with a fixed scale. It performs no floating-point operations and returns the exact integer representation. It accepts signed zeros and subnormal operands. It rejects NaNs and infinities, including an infinity multiplied by zero. It does not specify a rounded binary32 result, floating-point exceptions or the sign of a zero sum.

### Run a cancellation test

From the repository root on Windows x64, use the supplied [256-byte input](cancellation.bin).

```powershell
.\cmd\build.cmd
.\out\empdev.exe file mathematics\dot32.emp mathematics\cancellation.bin - -
```

The three products are $2^{254}$, $2^{-298}$ and $-2^{254}$ in that order. In ordinary left-to-right binary64 addition with rounding to nearest the middle term is lost, giving zero. Here the returned scalar is the pair count `3`. The 80-byte output begins with `01` and ends with `03000000`. Its signed integer is 1, so the exact dot product is $2^{-298}$.

This approach belongs to the established family of wide fixed-point accumulators. See the [binary32 format](https://docs.oracle.com/cd/E19957-01/806-3568/ncg_math.html) and [Berkeley’s exact dot product accelerator](https://www2.eecs.berkeley.edu/Pubs/TechRpts/2018/EECS-2018-51.html). The width below follows from this program’s operand and count limits.

## Wire contract

The image is 1,168 bytes with 144 profile 1 cells. It consumes exactly 256 bytes. All integer fields are little-endian.

| Byte indices | Input |
|---|---|
| 0–73 | Signed two’s-complement accumulator S, 592 bits, in units of $2^{-298}$ |
| 74–75 | Zero |
| 76–79 | Unsigned count N of pairs already included |
| 80–87 | Unsigned block count n, 0 through 21 |
| 88–255 | n pairs, each a binary32 bit pattern followed by the other binary32 bit pattern. Every remaining byte must be zero |

Start with 80 zero bytes. On success the scalar is N + n. Output bytes 0–79 replace the whole previous state. A zero-length block is allowed. Preserve the exact returned state and the association with the input stream. The caller decides when the stream is complete. A duplicated block is counted again.

For a valid image and sufficient credit, an invalid frame size gives status 12. Failed checks on the count, state, padding or finite operands give status 37. The total cannot exceed 4,294,967,295 pairs. Budget exhaustion yields status 32. No error publishes a partial output. The structural cost bound is 17,593 cells per call. Actual charges vary with operand exponents and signs. The program is unsuitable where the operand-dependent execution path must be secret.

### Arithmetic

Let E be the 8-bit encoded exponent, F the 23-bit fraction and s the sign bit. For finite numbers let $M=F+2^{23}[E>0]$ and $D=\max(E,1)-1$. Then the value is $(-1)^s M2^{D-149}$. In the accumulator’s units one product contributes

$$
(-1)^{s_1 \mathbin{\mathrm{xor}} s_2} M_1 M_2\, 2^{D_1+D_2}.
$$

The product of significands is below $2^{48}$ and the combined shift is at most 506. Every contribution has magnitude below $U=2^{554}$. For fewer than $2^{32}$ products the absolute sum stays below $2^{586}$. This fits in a signed 592-bit result, including every prefix and every permutation.

The program splits the shift into a 16-bit digit index and a remainder below 16. Shifting the product by the remainder uses at most 63 bits. It starts at the selected digit because all lower digits of the added magnitude are zero. For each remaining digit it adds a carry or subtracts a borrow. In subtraction the unsigned temporary is $65536+a-b-c$, where a and b are digits and c is zero or one. It is between zero and 131,071 inclusive. The terminal carry or borrow is discarded modulo $2^{592}$.

### State integrity

For N = 0 the accumulator must be zero. Otherwise the program checks $-NU\le S<NU$ using the high 38 bits. This is a necessary coarse range check. It does not establish exact reachability. For example, $S=-U$ with N = 1 passes even though every single product has strictly smaller magnitude. The accepted interval is closed under the update with increasing count. State authenticity, input acquisition, physical units, measurement error and application suitability remain caller responsibilities.

## Verification

Run in a fresh checkout with [test dependencies](../tests/README.md), the [Rust evaluator toolchain](../reference/README.md) and Lean 4.19.0.

```text
python -O tools/build.py
python -O tests/dot32.py --full
python -O tests/dot_mutations.py
python -O tests/dot_proof.py
```

- The [integer proof](proof/Carry.lean) establishes the digit recurrence by induction. The [signed proof](proof/Exact.lean) covers streams of bounded terms. It assumes correctly decoded sign, significands and shift. It does not verify the binary decoder, skipped zero digits, layout, assembly or host. The [proof check](../tests/dot_proof.py) inspects dependencies and tests rejection of a changed recurrence.
- The [numerical comparison](../tests/dot32.py) uses exact rational products after host conversion to binary64, plus explicit powers of two. It compares the assembly and Rust replies, with an additional executable specification check on selected rows. The [expanded run](../evidence/b7/dot32-full.json) covered 100,482 requests including all 65,536 exponent pairs with selected signs and fractions. The [PCP-OS capture](../evidence/b7/run_dot32.json) covers 61 frames. Append `--work PATH_TO_LAB` to the numerical test to boot the guest. The guest sees supplied snapshots for this test.
- The [single-bit sweep](../evidence/b7/dot-mutations.json) tests a fixed battery of 141 inputs. Of 9,344 changes, 6,754 broke validation, 2,446 changed observed application data or status, and 94 changed only accounting or offsets on these tests. The other 50 agreed on every tested reply. Some alter writes to initially zero registers or bits masked away later. No general equivalence claim follows.

The program can accumulate very large numbers of products within its count bound. The tests did not process billions of input pairs. They include synthetic near-limit states to examine the boundaries.
