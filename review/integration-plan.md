# Integration and interaction plan

Decisions after [B4](B4.md), under [AL-01](parent.md). Record changes to this plan separately. Emperor is intended for machine-written programs on desktops and on small targets. Both environments need I/O. Neither should require a program to own a native address. The existing interpreter has no scheduler, system calls, allocation or I/O opcodes. The experiments below can fail without changing a single existing program.

## B5 · Lean and Rust

Identify the exact bytes and the claim separately. Try to prevent a successful build of an irrelevant theorem from counting as evidence for an application.

1. For [reserve.emp](../examples/direct/reserve.emp) give a theorem on literal bytes, little-endian inputs, budget and the entire result. Test the last permitted budget, the first forbidden budget, 6 versus 7, and input length before budget validity. Zero result is ambiguous at 6 versus 7. Target a theorem free of native reduction assumptions. Include the actual dependency list, independently written claim type, a fresh kernel replay where possible and negative controls for changing either claim or artifact. A statement in a model requires separate implementation evidence.
2. Build an optional caller for the unchanged x86-64 engine in Rust with core alone. Keep exclusive aligned storage and distinguish host failures from program traps. No unchecked status-to-slice conversion. Compile and use it on the host and in the research guest. Check disjointness, truncation, failure after success, preserved request and byte-for-byte results on both profiles. Reject a build with unexpected dependencies. Keep the assembly-only path.
3. Compare the [AnTT checker boundary](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/antt/README.md#trusted-base), [rules](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/antt/docs/kernel/proved.md) and [Rattle recheck](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/bootstrap/recheck/README.md). In particular, isolate assumptions about the statement, elaboration, serialization, cache, checker and native code. Use Lean directly. Replaying in the same kernel leaves shared failure modes. Fable's experimental machine model will remain separate.
4. Retest the compact engine after firmware handoff. The [original cycle](B2.md) used the preceding engine. Preserve that evidence.

## I/O and asynchronous operation

Design over events before adding language mechanisms. A call consumes an immutable snapshot. Its published output can propose a bounded state change and an action. A trusted adapter checks the transition, identifies which resource the caller supplied, owns the actual buffer, initiates an operation and later delivers a completion. Program return, admission, submission, completion, observation and persistence are different events. Reject stale events, bound outstanding work and define what happens when a queue fills. Avoid direct reuse of an in-flight mailbox or exposing program-controlled pointers. Give each test an explicit stopping condition.

| Historical constraint | Test and consequence |
|---|---|
| [C on Linux, partial writes](https://man7.org/linux/man-pages/man2/write.2.html) | Accept a prefix, then block or fail. Retrying the entire record can duplicate bytes. Keep progress and define zero progress. Successful write alone gives no durability guarantee. |
| [Descriptor reuse on close](https://man7.org/linux/man-pages/man2/close.2.html) | Delay a completion, recycle a numeric slot and redeliver. A slot number alone cannot identify an operation. Check exhaustion before a generation wraps. |
| [Windows cancellation](https://learn.microsoft.com/en-us/windows/win32/api/ioapiset/nf-ioapiset-cancelioex) | Cancel A, request B on the same storage and then complete A successfully. Prove or test that B cannot acquire that storage until completion of A has been accounted for. Tag comparisons alone cannot prevent a late physical write. |
| [Rust scoped thread issue 24292](https://github.com/rust-lang/rust/issues/24292) and [destructor leakage](https://doc.rust-lang.org/nomicon/leaking.html) | Forget an observer. Memory safety must survive indefinitely without a destructor running. Allow capacity loss as a separate liveness issue. |
| [Assembly wakeup race](https://docs.rs/x86_64/latest/x86_64/instructions/interrupts/fn.enable_and_hlt.html) | Put readiness between a poll and a wait. Require an arm-and-recheck protocol or a demonstrated equivalent. Instruction ordering depends on the environment and interrupt class. |

Compare hostile schedules in a deterministic model with a real device or stream path. Count successful external bytes separately. No implied exactly-once effects across a crash. The OpenAI guest and host both favor explicit completions. Neon challenges premature interpreter expansion. A choice of event protocol should be justified by at least two applications or kept experimental.

## Performance review

The second external review infers a processor mechanism from address shifts in [B3](B3.md). The hypothesis is plausible. Test equivalent calls across all four allowed residues modulo 64, both same and shifted addresses, and randomized order. Compare isolated clears with and without each sweep, compare a different store loop, and distinguish mailbox offset from code placement. The two private clears write 12288 bytes. The separate result clear adds 288 for 12576 bytes total. These are architectural lengths, not measured bus traffic. Do not change system clock settings. No extrapolation to other processors.

Check deferred or reduced entry clearing, memory-op validation and group dispatch separately. Retain the final private clear, error priority and existing 16-byte alignment contract. Require correctness gates before speed comparisons, report losses as well as wins and retain a baseline with unchanged text. Benchmark desktop workloads against separately compiled implementations with matching outputs. Consider the additional instructions or calls in [the first review](outside1.md) only after measuring the cost of current programs. Any extension needs a versioned semantics and a refusal path for older targets.
