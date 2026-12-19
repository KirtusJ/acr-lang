# ACR Lang

ACR Lang is an experimental, general-purpose binary language for bounded computations. Programs are bytes. Names in the documentation describe operations for reviewers and tool authors. There is no source language to parse.

The intended starting point is an x86-64 implementation in assembly, a small independent definition of the machine and binary examples shared between a host and PCP-OS. An application of [ACR Core](https://github.com/KirtusJ/acr-protocol) will exercise the language without giving the application special instructions or authority.

**Baseline B3** tests a separate 2325-byte engine with packed operand validation. [Lean statements, PCP-OS results and timing controls](review/B3.md) include an apparent slowdown reproduced by moving the request buffer within a single implementation.

**Baseline B2** exercises the same engine in a [cooperative scheduling experiment](review/B2.md), inside PCP-OS and after a virtual UEFI handoff. Its deliberate policy error triggered the expected veto in both environments.

**Baseline B1** adds bounded control, scratch and staged output. The 2296-byte x86-64 engine ran in PCP-OS and on the Windows host. See [B1 results and replay](review/B1.md), [profile 1](spec/1.md) and [four programs](examples/profile1.md).

**Baseline B0** runs a 1334-byte assembly engine on Windows x64 and in PCP-OS. It checks the entire program before execution. Arithmetic failures, out-of-range reads and budget exhaustion have distinct results. No fitness for safety-critical deployment has been established.

- [Build, replay and limitations](review/B0.md)
- [Instruction encoding](spec/0.md) and [entry interface](spec/abi.md)
- [Binary programs](examples/) and [PCP-OS measurements](evidence/b0/)

- [Parent review, scope and acceptance criteria](review/parent.md)
- [Reference implementations and limits of comparison](review/precedents.md)

The repository contains original project work. Existing projects and protocol sources remain under their own terms.
