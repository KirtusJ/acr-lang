# Review and reproduction

[Parent ACR](parent.md) defines seven questions. The [scaling review](scale.md) describes obligations beyond a single call. Approval for a safety-critical deployment remains open. Each baseline records the scope tested, relevant failures and the parts still trusted.

| Baseline | Question | Evidence |
|---|---|---|
| [B7–B9](B7-B9.md) | Can a consuming stage rely on its input, credit and generated programs? | [Tagged evidence, open limits and separate experiments](B7-B9.md) |
| [B6](B6.md) | Can Emperor build and check a program and carry state between calls? | [Construction](../examples/construct/README.md) · [Library](../library/README.md) · [Records](../evidence/b6/) |
| [B5](B5.md) | What can Lean check about one binary, and how can Rust call it? | [Lean](../proof/README.md) · [Rust](../rust/README.md) · [Records](../evidence/b5/) |
| [B4](B4.md) | Can two collaborators supply working kernels and applications directly as bytes? | [Original images](../examples/direct/) · [Guest results](../evidence/b4/) · [Emperor migration](emperor.md) |
| [B3](B3.md) | Does a packed validator reduce elapsed time while preserving diagnostics? | [Placement controls](../evidence/b3/) · [Bit-vector statements](../proof/Predicates.lean) |
| [B2](B2.md) | Can the language make scheduling decisions after firmware handoff? | [Plan](B2-plan.md) · [Guest and firmware](../evidence/b2/) |
| [B1](B1.md) | Do bounded control and staged output cover larger algorithms? | [Plan](B1-plan.md) · [Comparison](../evidence/b1/) |
| [B0](B0.md) | Can a binary-only scalar engine run on the host and in PCP-OS? | [Design](design.md) · [Original records](../evidence/b0/) |

[Integration plan](integration-plan.md) sets the next Lean, Rust, I/O and performance checks. [External findings and Tidebird](outside1.md) record program replay and challenges to the language design. [Arcade](arcade.md) tests a complete game and a delayed pause. [Rook](rook.md) compares four scheduler images. [Reference systems](precedents.md) place the design in context. The [benchmark guide](../bench/README.md) separates measured comparisons from proposed ones. Use the relevant Git tag for a historical source tree. Later documentation may use current filenames for the same bytes.

## A small local replay

From the repository root, with Python 3.11 or later, Clang and LLD on the path, start with these commands on Windows x64.

```text
python -O tools/build.py
python -O tests/migration.py
python -O tests/adapter.py
python -O tests/validators.py
python -O tests/direct.py
python -O tests/direct_apps.py
python -O tests/direct_guest.py
python -O tests/receipt4.py --rebuilt
python -O bench/analyze.py
```

This sequence assembles local binaries and checks the recorded PCP-OS payloads. A fresh boot is a separate operation. [B0](B0.md) lists the external research image and tool requirements. Use trusted tools and a disposable virtual machine. No firmware installation is needed. The [B4 guide](B4.md) includes direct program replay and proof commands.
