# AI integration for binary program authors

Emperor is machine-first. A model can emit the actual instruction cells. A tool can also supply the bytes directly to the [machine interface](../spec/abi.md). Human explanations are optional context for reviewers. They never authorize operations. The executable artifact is always the binary image.

The [offline adapter](run.ps1) demonstrates two tasks. A caller chooses the task and input independently of any model. A proposal cannot select a file, command, network operation, program budget or permission. Use only a trusted build and caller-controlled arguments. Run in a separate, limited process with an external timeout when integrating a service. This example neither implements an MCP server nor provides OS isolation. The separation follows the [MCP tool guidance on validating inputs and outputs](https://modelcontextprotocol.io/specification/2025-06-18/server/tools#security-considerations).

## Using Puffin predictions

[Puffin](https://github.com/KirtusJ/Puffin) and Emperor have an explicit integration for low-resource, local use. Puffin computes next-token scores. Emperor ranks them and detects a change of winner between checkpoints. The [working example](puffin/README.md) accepts a fresh prompt or replays a saved binary score table with two fixed programs. No generated token chooses a tool or file path. Other models can supply the same score layout if their token mapping and masking agree.

The [integration guide](../docs/integration.md) covers both untrusted program proposals and model predictions as data.

## Run

Build from the repository root on Windows x64 with PowerShell 7.2 or later.

~~~powershell
./cmd/build.cmd
pwsh -NoProfile -File ai/run.ps1 ai/submissions/distance.json distance ffffffffffffffff0100000000000000
pwsh -NoProfile -File ai/run.ps1 ai/submissions/mean.json mean ffffffffffffffff0100000000000000
~~~

Inputs are two little-endian unsigned 64-bit words as 32 lowercase hex digits. The replies here give 18446744073709551614 and 9223372036854775808, respectively. The scalar is a decimal string to avoid the JSON integer interoperability limit discussed in [RFC 8259 §6](https://www.rfc-editor.org/rfc/rfc8259#section-6). With the required arguments present, a rejected proposal returns exit 1 and only `{"error":"rejected"}` on stdout. Ignore all results unless exit is zero.

## Producer interface

Use the [JSON Schema](request.schema.json) for generation. Each record is exactly eight bytes encoded in transport order. The [adapter](proposal.ps1) also rejects duplicate decoded keys, non-ASCII data, non-printable decoded reasons, payloads over 4,096 bytes, and noncanonical register numbers such as 1.0. The schema alone cannot check these wire constraints. See [RFC 8259 §4](https://www.rfc-editor.org/rfc/rfc8259#section-4) and [JSON Schema validation](https://json-schema.org/draft/2020-12/json-schema-validation).

* Submit 1–18 plain [profile 0 cells](../spec/0.md). The opcode list is in the schema. Only predicate zero is available. Use registers 0–14. Return names a register. Never submit a return instruction. Reason is inert printable ASCII.
* The adapter supplies the 16-byte input contract, zero output length, temporary 15 and zero padding. [reserved.emp](../library/packer/README.md) validates the recipe and builds the program with a separate budget of 15,784. The host reconstructs and compares the complete expected reply, including padding. The engine checks the new image under one step per instruction including return.
* The host independently computes the requested result using unsigned little-endian decoding and arbitrary-precision integers. It releases a value only after the contract agrees on this input. The result includes the input hex, task, image SHA-256 and both step counts. Never execute or echo text from the reason field.
* The adapter trusts the installed PowerShell host, OS, checkout, temporary directory and launcher. It does policy, framing, staging and verification. The generated programs and the builder are Emperor. No model SDK, compiler or Python participates in a call.

## Recorded examples

| Task | Definition | Proposal | Packed request | Program |
|---|---|---|---|---|
| distance | Greater operand minus lesser | [Cells](submissions/distance.json) | [256 bytes](recipes/distance.req) | [88 bytes](targets/distance.emp) |
| mean | Floor of the mathematical sum divided by two | [Cells](submissions/mean.json) | [256 bytes](recipes/mean.req) | [88 bytes](targets/mean.emp) |

Both original submissions took 2,374 builder steps and nine program steps each. Run [the checks](../tests/proposals.ps1) for 100 boundary pairs per task, 25 rejection cases and one coincidental match. A constant zero passes the zero input for mean and fails on (2,0). Passing one call does not establish a program's correctness. The checked-in [Lean arithmetic](Arithmetic.lean) proves the unsigned expressions and absence of wrap at width 64, assuming the documented operation meanings. Run `lean ai/Arithmetic.lean` with Lean 4.19. Its bit-vector decision procedure uses Lean.ofReduceBool. It neither decodes the submitted bytes nor proves the host. The small trial has no population-level success estimate.
