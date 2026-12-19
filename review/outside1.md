# External review of the two profiles and Tidebird

The review covered the earlier B1 tree. Fable, Neon and the OpenAI harness received the findings. These dispositions refer to [B4](B4.md). Re-execution took place here. Agreement among readers of the same specification has limited evidential weight.

## Findings on the language

| Reported issue | Resolution and remaining check |
|---|---|
| Fibonacci index | Corrected the [description](../examples/profile1.md). The second component at 95 is F₉₆. The stronger [Lean bound](../proof/Euclid.lean) uses F₉₄ and gives a witness attaining 92 reductions. |
| Scratch and staging | [Region lemmas](../proof/Bounds.lean) now cover 2048 scratch bytes and the variable output size separately from input. Address translation by the binary remains an obligation. |
| Signed multiplication | [updateFits](../proof/Control.lean) puts the nonnegative loop update below 2⁴¹. Both factors and the product then fit in signed 64 bits. The assembler register invariants still need justification. |
| Sweep order | The [compact probe](../pcpos/sweeps.inc) sets its own sort input length. Historical captures retain their original dependency. |
| Linux | The adapter's stack arithmetic is plausible. The Windows and PCP-OS runs at B4 leave Linux untested. |
| Clearing on rejection | Inspecting [the path](../engine/run.s) confirms 288 + 6144 + 6144 bytes written for clearing in the compact build. Dropping an entry clear must preserve initial reads on success. Dropping the exit clear would violate the ABI. Retain both pending a measured alternative. No accepted result from the attempted standalone wipe analysis. |
| Host type checks | [Adapter tests](../tests/adapter.py) exercise 90 improper arguments against both decoders and five runners. Python object rules lie outside the wire format. |

Early exit could keep the same conservative loop ceiling. A counted exit still needs a target, nesting rule, frame effect and a simulation into the abstract cost relation. An exit cannot simply inherit the behavior of bounded fallthrough. GCD already has data-dependent charges within its fixed number of iterations. Predicate arithmetic, immediates and acyclic calls need evidence of material gains relative to the added rules. Retain the two profiles. A separate byte inspector and a stronger connection between exact programs and proofs would serve auditors without adding new instruction forms. Full machine refinement remains open under [question C](parent.md).

## Independent replay of PR 2

The standalone HTML received by the reviewer lacked provenance. The [pinned PR tree](https://github.com/KirtusJ/emperor-lang/tree/03b8e3f3901af794a83fe776c25dcf3c0904d249/examples/tidebird) contains the program and generator. The test reads only the pinned HTML as data and the historical binary. It runs no submitted script. The original filename belongs to that snapshot.

[An independent checker](../tests/tidebird.py) builds a graph on position and tide, toggling tide on every move including waiting. Reversibility follows from checking the current cell and destination under opposite tides. Starting at both goal states, breadth-first traversal labels the reachable component by one plus distance. For every state the checker compares all five successor entries, distance, reachability count and the legal one-step descent of hints. Roots and unreachable states have no hint. A zero hint at an active nonterminal would fail. The HTML should still guard against a zero hint if future tables can be incomplete.

| Island in file order | Reachable states | Minimum moves |
|---|---:|---:|
| 1 | 26 | 11 |
| 2 | 22 | 11 |
| 3 | 54 | 17 |
| 4 | 75 | 20 |
| 5 | 77 | 23 |

All 35 embedded pages match the reference and both native profile-1 engines. Two fresh offline PCP-OS trials reproduced the same 35 complete result frames and [digests](../evidence/tidebird.json). The host also checked 20 seeded boards on both engines and rejected ten altered distance or hint tables on the supplied islands. The generator, browser behavior, accessibility and authorship remain outside this test. Reproducing a computation does not establish how a particular file was originally created. The contribution remains separate from the language tree.

With the pinned Git object available locally, run from the repository root. Fetch the original commit into the object database first if needed.

```text
git fetch origin 03b8e3f3901af794a83fe776c25dcf3c0904d249
python -O tools/build.py
python -O tests/tidebird.py
python -O tests/tidebird.py --work PATH_TO_WORK
```

The optional final command requires the [PCP-OS research environment](B0.md). Compare the response digest on an identical input and toolchain. Firmware and full serial log digests can depend on the machine.
