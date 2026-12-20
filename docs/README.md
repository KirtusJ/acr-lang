# Emperor documentation

For native x86-64 functions start with the [assembler](../native/x64/README.md), [instruction contract](../native/x64/contract.md) and [verification](../native/x64/verification.md). Use an existing language for scripting and link the object or call a library.

The following guides cover Emperor Core. To run an `.emp` file, a caller supplies the program bytes, an input of exactly the declared length and a step budget. The engine checks the complete image, executes it and returns a record. A caller can use the record to distinguish invalid instructions, a computation that stopped early and a completed calculation.

## Learn by running a program

1. **[Sort 16 bytes](quickstart.md)** on Windows x64. Run the same program twice, take away the last step and see what happens to the output.
2. **[Write a program in five instructions](authoring.md)**. Encode a checked byte increment, locate the instruction that fails on `ff` and test every input.
3. **[Connect a model](integration.md)**. Inspect a proposed program for the mean of two numbers, reject a mismatched task and compare two Puffin predictions.

## Work with applications

Boot [Emperor OS](../systems/rook/README.md) under QEMU to inspect the task trace or use the scientific calculator. See [native Folio](../apps/folio/native/README.md) for a Windows example with a single rendering worker.

Try [Folio Press](../apps/folio/press/README.md) to produce an illustrated numerical note from a single digit and a text document.

Follow [Emperor scripting](../scripting/README.md) to carry a calculation across successive invocations. See the [Windows service interface](../desktop/README.md) for host operations and [Folio](../apps/folio/README.md) for the PDF workspace.

## Choose a calling interface

| What you have | Interface | What you need to check |
| --- | --- | --- |
| One image and up to 256 input bytes | [Command line](../cmd/README.md) | Process exit, engine status and application result |
| A program that produces another program | [Development adapter](../cmd/empdev.md) and [recipe packer](../library/packer/README.md) | Producer verdict, exact exported bytes and target behavior |
| Fixed-width records | [Record adapter](../cmd/empfold.md) and [missing sequence numbers](../examples/sequence/README.md) | Record width, running count, final phase and scalar |
| A byte stream split across calls | [Stream adapter](../cmd/empflow.md) and [decimal parser](../examples/flow/README.md) | State at chunk boundaries and credit for the complete job |
| An embedding application | [x86-64 ABI](../spec/abi.md) and [Rust binding](../rust/README.md) | Exclusive workspace ownership and lifetime of the returned bytes |

## Read the contract

Start with [profile 0](../spec/0.md) for the header, registers, arithmetic and diagnostic order. [Profile 1](../spec/1.md) adds conditions, bounded loops, scratch memory and output bytes. Both profiles can return an unsigned 64-bit integer. For multiple calls, [composition](../spec/composition.md) explains how to charge attempts, carry state and decide when to release a result.

The [example catalog](../examples/README.md) describes the meaning of individual results. The [verification guide](../tests/README.md) separates executable checks, comparisons against the [Rust evaluator](../reference/README.md) and [proofs of specific properties](../proof/README.md). For instance, a sorting test needs to check that every input byte occurs the right number of times. An ordered output alone would also accept sixteen zeros.

[Emperor project](../README.md) · [Specification index](../spec/README.md) · [Library](../library/README.md)
