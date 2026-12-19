# Design decisions before baseline B0

## G2 · Best case

A byte stream with fixed instruction boundaries and one authority boundary can represent useful bounded programs. An isolated program receives a value, finite bytes and a budget through its invocation. It can compute a result or stop with a specified failure. There is no need to expose host pointers to make a buffer accessible. This trades a general operating system interface for a small computation that an operating system can invoke. General use here includes data processing, numeric decisions and review instruments. The suitability of a controller, file server or arbitrary driver does not follow.

Fable proposed a typed operand stack with bounded structural loops, regions, acyclic calls and a separate limit on actual work. Neon proposed fixed-width little-endian fields, ordered sections, a diagnostic with a byte offset and an independent verifier before writing the assembly. The OpenAI harness proposed making Core the first ordinary application, separating a refuted proposition from successful replay of its witness. Codex proposed fixed register classes and a single caller-owned buffer for each invocation. These are summaries of relayed, independently generated proposals. No consensus is implied.

Use their intersection first. A fixed set of registers with distinct unsigned-integer and Boolean positions removes stack underflow and fixes the meaning of each source and destination before execution. Direct input loads are checked against an exact size. B0 computes one scalar. A later profile can add structured control with explicit fuel and transactional output. Keep types and effects closed until there is an unmet use requiring more. Delay all dynamic allocation, aliasable pointers, recursion, code generation, host imports and concurrency.

The two important objections to this decision are pressure on the register file and repeated copying. Revisit this choice with an algorithm that moves data, a decision that depends on input and an actual review operation. Use an independent implementation first to find specification ambiguities. A reference implementation can be wrong, so include manually predicted answers from outside it.

## G3 · Initial challenges

| Challenge | Discriminator | Consequence of failure |
|---|---|---|
| A malformed image is partly executed before rejection. | Put a trapping first operation before an invalid final cell and give it zero fuel. | Revise ordering and recheck the entire accept/reject boundary. |
| Length arithmetic wraps or an unaligned word reads adjacent storage. | Exercise zero, seven, eight and 256 bytes, the last valid offset, one beyond and the largest word. Alter inactive storage. | Hold memory claims even when the returned value looks correct. |
| The interpreter mishandles a source that is also the destination. | Test each alias pattern for multi-source cells, division, shifts and a conditional assignment. | Reopen the semantics of simultaneous reads. |
| Finite programs take impractically long. | Charge every dispatched instruction. Test both sides of exhaustion including before return. Require a bound on validation and skipped paths as well. | Reject elapsed-time guarantees and any unchecked unmetered work. |
| Input and program errors are conflated. | Demand exact status, location, spent count and output, including multiple simultaneous defects. | Keep the conflicting result even if both engines reject. |
| Assembly safety is assumed from the abstract machine. | Inspect emitted text, run the same bytes on two platforms, compare independent results and probe state outside the declared write set. | Record observed divergence separately from the general unresolved refinement claim. |
| A review status is treated as a capability or a proof. | Change a counterexample, the scope, or a declared extension while preserving a favorable label. | Narrow the instrument and withhold the unsupported inference. |

Each baseline is an experimental construction in the parent investigation. Compare its bytes, examples and checks against its own fixed contract. A change in that contract invalidates dependent evidence. Re-examine the affected cases before carrying results forward. Every known unsupported module or profile must be rejected on input to the corresponding checker. Future discipline modules belong above the machine, with an external identity, version, scope, evidence and authority check. The execution engine has no module loader.

## Exchange at opening

The first Neon interaction did not complete. The harness rejected it. A second bounded request produced the position summarized here. Claude Code returned Fable 5.2 and the OpenAI harness selected GPT-6.3 Astra. Each response was read after process exit. All three were design work. A provider response is evidence of a proposal only.
