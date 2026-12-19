# Parent review AL-01

## G1 · Scope and evidence at opening

The repository owner directly commissioned a constructive Adversarial Claim Review on 19 December 2026. The assignment is to create, exercise and publish successive baselines of a lightweight general-purpose machine-first language. The strongest intended target has a canonical binary form, no dependency beyond machine code or assembly, and works on bare metal. The principal environment is PCP-OS, with parent-host checks. Safety takes priority over features. The intended ten-hour investigation is a work period, never a route to automatic approval.

The user authorized work in KirtusJ/acr-lang, initially empty. That authorization does not cover modifying the source protocol, deploying to production, writing firmware or using a physical target as a disposable test system. The work uses bounded disposable VM images. All public baselines are experimental. The user retains deployment and acceptance decisions.

### Method and responsibilities

Use the FULL procedure of [acr.core 1.0 at 532032d](https://github.com/KirtusJ/acr-protocol/blob/532032da7f9b6182f3da14076672cb0a590ec90f/method/MODULES/01_Core/SOURCE/Specification.md). SHA-256 of the retrieved specification is `649211ff2d765e06b5d5eb31dc80af6f97aedea242f2dcb5b77b3fa270ef34d6`. The packaged 12 November reference has the same component version and a different digest beginning 39efd83b. The linked 13 November text governs this work, including its calibration provision. The working technique is Astra 1.0.0. No specialist modules are selected or implemented. Their future scope must be explicit and cannot change a running program by implication.

The participants are peers. Codex handles the workstation, dispatch, integration, record and return of results. Fable, Neon and the OpenAI API receive a relayed brief and participate in design, challenge and construction. Every participant may disagree. No participant grants another's work automatic acceptance. Shared infrastructure and the overlap of author and assessor duties limit independence. A bounded additional source search contributes leads only.

Access is TOOL_ASSISTED, with EXTERNAL_INSPECTED references. Work starts REASONED and is marked EXECUTED only for observed checks. Source, fixtures and artifacts are INSPECTABLE. Model internals and provider operation are BLACK_BOX. Calibration Record is NONE for each participant in this configuration. No enforceable blind, independent hardware, protocol certification or measured uptake claim is made. Keep credentials, raw sessions and private workstation information out of published records. Stop on an eligible halt and distinguish an ended dispatch from an unobserved remote effect.

### Questions fixed before coding

| ID | Claim to try to defeat | Required evidence and boundary |
|---|---|---|
| A | A program has one decoding. | Specify field widths, endianness, reserved bits, lengths, error precedence and versions. Check round trips, truncation, extension, unsupported forms and mutated bodies. Distinguish syntactic uniqueness from equivalent computations. |
| B | An accepted program runs within declared limits or fails in a defined way. | Define an abstract step, initial and final state, arithmetic, valid control transitions, memory authority, budget and traps. Test boundary values and counterexamples, including non-executed paths. Establish precisely which properties have proofs. |
| C | The executable implements that machine. | Compare an independent implementation against actual assembly on host and PCP-OS. Bind program bytes, implementation, outputs and diagnostics. Treat finite agreement as test evidence. |
| D | The executable core can operate without a parent language. | List assembler, loaders, proof and test tools separately. Inspect the final bytes for external runtime needs. Distinguish an OS process from direct firmware or bare-machine execution. |
| E | The language serves more than review workflows. | Require different algorithms with real input, control, arithmetic and data processing. Identify cases in which the design trades usability for a smaller assurance obligation. |
| F | ACR Core can use the language without granting authority to a computed result. | Implement scoped mechanical obligations in ordinary programs, test an incorrect witness, missing evidence and an unauthorized extension. Map each checked condition to a source clause. List the remainder, including human judgment. |
| G | It could be relied on in a mission-critical deployment. | Treat this as unresolved. Test infrastructure and formal fragments cannot qualify a target. Record residual trust, integration risks and unsupported use explicitly. |

Start with the best case, then map challenges, build and check bounded versions and inspect the public deliverables. Keep withdrawn claims visible. Each release record identifies assumptions, relevant failures, actual coverage, reproduction instructions and the effect on A–G. Reopen earlier commitments if their meaning changes. A useful smaller result leaves the stronger question visible.
