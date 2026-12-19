# Development with an existing Emperor runtime

Two ordinary profile 1 programs operate on other small programs. A third, the [adder builder](../construct/README.md), produces a new one. These commands need the built Windows adapter and the listed Emperor files. They use no source compiler, library generator or scripting runtime to process the input. See [building and operating assumptions](../../cmd/empdev.md).

In a fresh working directory, set paths to the repository or run from a trusted checkout with these output names free.

```powershell
.\out\empdev.exe file examples\construct\adder.emp - 0500000000000000 five.emp
.\out\empdev.exe subject examples\construct\accept.emp five.emp 0500000000000000 -
.\out\emperor.exe five.emp 0700000000000000
```

Check the exit code after **each** command. Require a verdict of 1 on the second. The first writes a 56-byte program. The third should return 12. Choosing another value in the second command gives a zero verdict and a successful process exit. No tool in this example grants permission to run the file.

```powershell
.\out\empdev.exe subject examples\develop\census.emp examples\answer.emp - -
.\out\empdev.exe subject examples\develop\rewrite.emp examples\answer.emp 000000000d000000010000002a000000 thirteen.emp
.\out\emperor.exe thirteen.emp
```

The counter returns 258, packed as `02 01 00 00 00 00 00 00`. The rewriter requests a single replacement of 42 by 13 at index zero. The last command runs the exported result. Reusing a destination fails.

## Binary contracts

| Tool | Subject capacity | Other input | Published result | Static bound |
|---|---:|---|---|---:|
| [census.emp](census.emp) | 256 bytes | Pad with zeros to 256 | Scalar with six static counts | 1,207 |
| [rewrite.emp](rewrite.emp) | 240 bytes | Pad to 240, append 16 bytes | New length and 256 output bytes with zero tail | 177 |

The counter accepts a header for either profile with 1–30 cells and checks zero padding. From least to most significant byte, the counts are total cells, constants (`01`), input reads (`04–05`), output stores (`44–45`), control cells (`30–33`) and scratch accesses (`40–43`). Top two bytes are zero. Counts include unexecuted arms. The tool does not validate the cells.

For N cells and M matches across the five disjoint families, the exact successful charge is `37 + 19N + 3M + 5(30−N)`. The first estimate charged each of five conditional end cells even when the condition was false. With no alternative, false skips the end. A match adds two body cells and one end. The resulting maximum is 697 on arbitrary envelopes and 694 on valid programs, which require a final return. A program of 29 constants and a return attains 694.

The rewriter suffix contains a little-endian u32 cell index, a little-endian u32 new constant, and the eight expected original bytes. The target must be an exact, well-formed `01` before the last cell of a 2–28 cell subject. A change to any expected bit defeats that match. Other cells remain unchecked. Padding is ignored and discarded. Success costs `65 + 4N`. Refusal in either tool uses trap 37. Results obey normal input and budget rules.

The tools do not identify a whole program by the contents of a single instruction. For file-based use the adapter validates the exact subject before padding and validates the result before export. Neither check establishes the meaning of the edit.

## Origin and tests

The OpenAI parent and PCP-OS guest harnesses independently supplied the counter and rewriter as hex. Both files preserve the supplied bytes. [The checks](../../tests/develop.py) cover every opcode at every supported census length in both profiles, guard and index changes, maximum-charge budgets and malformed subjects. [Adapter tests](../../tests/empdev.py) include a tool that lies about the output length.
