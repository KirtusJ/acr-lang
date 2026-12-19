# Emperor specification

Read [profile 0](0.md) first. It defines the 16-byte header, eight-byte instructions, operand ranges, integer semantics, validation precedence and the 288-byte result record. [Profile 1](1.md) extends it with structured conditionals, bounded loops, private scratch, staged output and a computable upper bound on fetched cells. The two profiles share an [x86-64 entry interface](abi.md).

A consumer must check the actual bytes. The file extension is `.emp`. Version and profile live at offsets 4 and 5. A kernel name, a familiar extension or a valid header never implies admission. Different programs can implement the same function.

See [software boundaries](scope.md) for the relationship to numerical and review software and [composition](composition.md) for the obligations of a caller.

## Resource limits

| Resource | Profile 0 | Profile 1 |
|---|---:|---:|
| Program cells | 1–1024 | 1–1024 |
| Input bytes | 0–256 | 0–256 |
| Integer and predicate registers | 16 and 8 | 16 and 8 |
| Published payload bytes, in addition to the scalar | 0 | 0–256 |
| Indexed scratch bytes | 0 | 2048 |
| Control nesting | 0 | 16 |
| Maximum budget in cells | 1048576 | 1048576 |

No import table, native pointers, ambient device access, heap or recursion is defined. These limits deliberately exclude many applications. The processor still executes a trusted engine. A low-level convention, finite tests and selected model proofs leave implementation faults possible.

## Worked image

The complete [answer.emp](../examples/answer.emp) in hexadecimal is shown below. Spaces and line breaks are for inspection only.

```text
a7 43 52 1a 01 00 00 00 02 00 00 00 00 00 00 00
01 00 00 00 2a 00 00 00
00 00 00 00 00 00 00 00
```

The first instruction loads 42 into integer register zero. The second returns it. A one-cell budget traps at the return, before any result is published. The [runner](../cmd/README.md) can reproduce both paths.
