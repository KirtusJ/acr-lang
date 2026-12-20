# Emperor Science

Science defines how data correspond to physical quantities. [Emperor Mathematics](../mathematics/README.md) supplies the numerical operations. A scientific model can be wrong even when every arithmetic operation is exact.

## Work along a planar path

For each segment use a constant force and a displacement measured in the same fixed orthonormal frame. The work is the sum of their scalar products, positive along the force. This is the piecewise constant case of the [work integral](https://openstax.org/books/university-physics-volume-1/pages/7-1-work). The caller declares newtons and metres. Unit labels cannot establish calibration, alignment or constancy along a real path.

Use PowerShell 7.2 or newer on Windows x64 in a trusted checkout.

~~~powershell
./cmd/build.cmd
./science/work.ps1 -InputFile science/square.bin -ForceUnit N -LengthUnit m
./tests/work.ps1
~~~

Each 16-byte segment contains four little-endian binary32 values, in order Fx, Δx, Fy, Δy. A nonempty regular file may span multiple batches. The script rejects incomplete records, unsupported unit labels, nonfinite components, insufficient step credit and overflow. The default shared budget is one million steps. Use `-Steps` for a different budget. The adapter calls [empfold](../cmd/empfold.md) once. [dot32](../mathematics/README.md) and [round32](../mathematics/round32.md) own the arithmetic. Inexact reports a change on final conversion to binary32, independent of measurement error.

[The square](square.bin) has unit steps right, up, left and down under the same force (16777216, 1) N. The work through three sides is +1 J. The whole path gives exactly 0 J in 4,753 steps. Sequential binary32 addition loses the second component and ends at −1 J. No experimental measurement is implied.

## Scientific calculator

[Rook Scientific RC-02](https://github.com/KirtusJ/emperor-lang/pull/5) is a separate application. Its [calculator source](https://github.com/KirtusJ/emperor-lang/tree/ee0be1076dc1e037736d8d6d844e9a20100752fb/experiments/rook-calc) combines Emperor numeric entry, guidance, sequencing and integer arithmetic with a native x87 extension. Its native vector dot operation does not implement the exact accumulator contract above. The optional [comparison](../tests/calculator.ps1) consumes the original exact.emp by hash. It covers GCD and LCM of 48 and 18 (6 and 144), and refusal of an overflowing LCM. It neither rebuilds Rook nor tests all its tools.

## Paths

Callers of the earlier numerical programs should use `mathematics/dot32.emp` and `mathematics/round32.emp`. The images retain their bytes. The historical [rounding receipt](../evidence/b8/round-proof.json) keeps its original namespace. The [receipt checker](../tests/receipt8.py) requires a reversible namespace translation and verifies the original source hashes.
