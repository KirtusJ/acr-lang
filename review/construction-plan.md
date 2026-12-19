# Experiments after B5

[Parent review](parent.md) · [Integration plan](integration-plan.md)

## Program construction

Can Emperor produce another Emperor program, verify its exact meaning for a restricted task, and run it through the unchanged engine? Two OpenAI collaborators supplied binary fixtures. The parent constructed a maker for checked addition by a constant. A separate session via the research guest constructed a checker from the stipulated template. The peers share a model family, the template and the specification. This is a small test of program construction and validation, with no proposed native code emitter.

The distinction between producing an artifact and validating its transformation has substantial precedent. [Tristan and Leroy](https://xavierleroy.org/publi/validation-scheduling.pdf) studied verified scheduling validators. [Rideau and Leroy](https://xavierleroy.org/publi/validation-regalloc.pdf) studied allocation and spilling. The question here is narrower. Can a fixed binary checker accept exactly one canonical 56-byte result per 64-bit parameter? A semantically equivalent alternative encoding should still fail this particular test.

1. Compare maker output against a separately written little-endian specification, including both halves of the parameter. Try all single-bit changes to the checker input and all two-bit changes to at least one input. Neon proposed paired mutations that must pass. A correct checker cannot establish who authorized the parameter.
2. Exercise a wrong but structurally valid output and an intentionally weakened checker. Check exhaustion, lengths, rejection after a successful call, and arithmetic overflow in the product. Force refusal by the downstream engine. Check which results, if any, become observable.
3. Use Lean to separate a universal statement about the mathematical template from any claims about these exact cells. Record the encoding, execution semantics and correspondence gaps. An argument about a reimplementation alone cannot certify the native artifact.
4. Feed the guest maker's output directly to the guest checker and then to the ordinary engine. The adapter owns immutable snapshots and the original constant. Compare complete replies, including failures, with the host. A changed identifier, size or missing check must not silently grant use of the output.

## Standard library

Fable is developing an experimental library on the two existing profiles. Preserve the existing canonical bytes and error priority. Check whether routines can be pasted at their stated nesting limits, whether all temporary values respect the calling convention and whether callers can distinguish malformed data, insufficient input and failed execution. Compare host, guest and independent rules. Include a case where a declared input length exceeds physical storage. Ordinary framed transport may refuse it before the engine can observe it.

## Asynchronous I/O

Test one authorized write at a time, with a fresh identity for each submission including short-write retries. The [Arcade race](arcade.md) shows why stopping a clock and receiving a completion are separate events. Test delayed success after cancellation, zero progress, partial completion, duplicates, wrong identifiers, exhaustion and caller refusal. Hold physical storage until the owner has a terminal observation. Try a real host operation and a guest replay, identifying the difference. No expectation of crash recovery, guaranteed progress or persistence follows from this test.

These are proposed checks. A failure may narrow or displace any baseline. The language has no ambient access to these observers or services.
