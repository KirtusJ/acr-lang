# Rounding an exact dot product to binary32

[round32.emp](round32.emp) converts an [80-byte accumulator](README.md#wire-contract) to a binary32 encoding. It rounds once to nearest with ties to even. Run it after the final product. Rounding a partial sum and using the rounded value to start another block loses information.

## Try a value just below a midpoint

On Windows x64 in the repository root, build the [file runner](../cmd/README.md) and use the [example state](midpoint.bin).

```powershell
.\cmd\build.cmd
.\out\empdev.exe file mathematics\round32.emp mathematics\midpoint.bin - -
```

A successful invocation returns the decimal string `5360320513`. In hexadecimal this is `0x13f800001`. The low word `0x3f800001` represents $1+2^{-23}$. The extra high bit indicates inexact rounding.

The state is the exact sum of two products. The four entries below are binary32 encodings in hexadecimal.

| First factor | Second factor |
|---|---|
| `3f800001` | `3f800000` |
| `33800001` | `3f7ffffe` |

Their sum is $1+3\cdot 2^{-24}-2^{-70}$. Converting to binary64 first loses the last term. The intermediate value is exactly halfway between `3f800001` and `3f800002`. Its even neighbor is the latter, one binary32 step above the required answer.

## Contract

The profile 1 program contains 141 cells in 1,144 bytes. Supply precisely the 80 state bytes, without a block count or further operands. The [state checks](README.md#state-integrity) and two zero padding bytes are required. A plausible state alone does not establish what was accumulated.

On success the byte output is empty. Interpret the unsigned 64-bit scalar as follows.

| Bits | Meaning |
|---|---|
| 0–31 | binary32 result including the sign |
| 32 | Rounded value differs from the exact input |
| 33 | Rounded magnitude exceeds the finite range, producing infinity |
| 34–63 | Zero |

A zero accumulator returns positive zero. A negative nonzero value that rounds to zero returns negative zero with bit 32 set. Overflow sets both bits 32 and 33. The two indicators are local to this operation. No floating-point status register or exception environment is specified. The [binary32 encoding](https://docs.oracle.com/cd/E19957-01/806-3568/ncg_math.html) and nearest-even rule follow [IEEE 754](https://standards.ieee.org/ieee/754/6210/). This program implements only the conversion described here.

The structural budget is 483 steps. For this image, a wrong input length yields status 12. Invalid count, padding or range checks yield 37 given sufficient credit. An exhausted step budget gives 32 during execution. Failed calls return no numerical result. The path depends on input values.

## Arithmetic

Use the nonnegative integer $x=|S|$ in units of $2^{-298}$. The minimum positive subnormal is $2^{149}$ such units. For $x>0$, let $h=\lfloor\log_2 x\rfloor$, taking $h=0$ at zero. Set $d=\max(149,h-23)$ and $s=d-1$. Divide $x$ by $2^d$ to get a retained integer $q$. Increase $q$ exactly when bit $s$ is one and either a lower bit is set or $q$ is odd. Adding the resulting integer to $(d-149)2^{23}$ gives a code on a grid with unrestricted exponents. A carry into the next exponent needs no separate normalization.

Clamp codes at or above `0x7f800000` to infinity. With the same scale as $x$, the overflow boundary is $2^{426}-2^{401}$ inclusive, the midpoint between the largest finite value and $2^{128}$ on the unscaled binary32 grid. Magnitudes up through $2^{148}$ round to zero. Both boundary ties go to the even code. The sign comes from the original accumulator.

The program constructs the magnitude in 19 little-endian digits of 32 bits, with 16 significant bits available in the last digit. It records a running bitwise OR **before** each digit. For $i=\lfloor s/32\rfloor$, digits $i$ and $i+1$ contain the guard bit and all retained bits. The OR at $i$ and the bits below the guard in this window determine whether any lower bit was set. The loop uses overlapping eight-byte scratch writes at four-byte intervals. Each subsequent write supplies the next digit. Reading a prefix uses only its low 32 bits.

## Files of pairs

The [record driver](../cmd/empfold.md) sends batches of up to 21 pairs to [dot32.emp](dot32.emp), checks the count after each batch and calls [round32.emp](round32.emp) once. The [example file](pairs.bin) has two pairs. It illustrates why rounding a partial sum before finalization can change the result.

## Verification and limits

Run from the root after [test setup](../tests/README.md) with the [independent Rust evaluator](../reference/README.md) and Lean 4.19.0.

```text
python -O tools/build.py
python -O tests/round32.py --full
python -O tests/round_faults.py
python -O tests/round_proof.py
```

- The [Lean theorems](proof/Round.lean) compare with **every** point on the extended grid and establish both thresholds. The [digit proof](proof/Prefix.lean) and [rounding proof](proof/Guard.lean) relate adjacent magnitude digits and the lower prefix to that rule, and bound the two indices. They assume the right magnitude digits and bit position. They do not establish the signed decode, scratch operations, leading-bit scan, packing, status flags or machine implementation. The [proof record](../evidence/b8/round-proof.json) lists dependencies and four changes that failed to compile.
- The [comparison](../tests/round32.py) searches for enclosing codes instead of extracting guard bits. The [expanded run](../evidence/b8/round32-full.json) covered 97,580 calls, including 4,016 states returned by the accumulator. Assembly and Rust replies agreed. The [PCP-OS run](../evidence/b8/run_round32.json) checked 62 supplied frames. Add `--work PATH_TO_LAB` to the expanded run to repeat that part.
- The [fault tests](../tests/round_faults.py) alter one byte at a time at 16 selected positions. Every edited program validates at the original bound. All 16 had a [distinguishing input](../evidence/b8/round-faults.json). For example, XOR in place of OR cancels bits at positions 0 and 32, turning the value $2^{148}+2^{32}+1$ into an apparent midpoint for rounding purposes. This sample measures neither general fault coverage nor a probability of failure.
