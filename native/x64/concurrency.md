# Shared word contract

A shared function reads one aligned 64-bit word, computes a candidate in registers and can attempt **one** atomic replacement. The caller chooses any retry policy. A private function can run on many threads with distinct exclusive slots, but its final store cannot safely implement a shared read–modify–write.

## Admission and ownership

Select `emx --shared` before the [command](library.md), or use `emx_check_shared(bytes, unsigned_length)` directly. The checker returns zero on approval and one on structural rejection. The default entry `emx_check` continues to require the private format. The [DLL marker](library.md#file-layout) identifies a homogeneous file. It cannot stop a host from using the same pointer with two contracts.

The caller provides the usual [Win64 arguments and stack](contract.md#call-boundary). R9 points to one initialized, naturally aligned, writable eight-byte word in ordinary coherent write-back memory. It must remain at the same address, disjoint from code and stack, until every caller has returned. This excludes device memory. Every overlapping access in this profile uses these rules. Initialize before launching workers and read the result after joining them. Never race this word with private output stores, plain host accesses, different-width operations, an allocator or an unmapping. A host language may impose additional requirements on foreign memory and atomics.

The byte checker cannot validate the address, mapping, lifetime, alignment or provenance at a call site. [The Windows example](../../desktop/concurrency/Native.cs) separates the allocation and its access methods. It allocates 128-byte-spaced words and puts guard values on each side. A read-only mapping can fault even on a failed comparison. See the write cycle described for [CMPXCHG](https://www.felixcloutier.com/x86/cmpxchg), the [Intel manuals](https://www.intel.com/content/www/us/en/developer/articles/technical/intel-sdm.html) volumes 2 and 3, and [aligned loads on Win64](https://learn.microsoft.com/en-us/windows/win32/sync/interlocked-variable-access).

## Encoding

The entry is exactly `4d 8b 19` (`mov r11, [r9]`). R11 is initialized and read-only throughout the variable body. R9 is inaccessible in the body. Use the [register instruction grammar](contract.md#byte-grammar) for at most 95 bytes, followed by `publish` instead of `commit` in text. R11 is legal as a source or comparison operand, including as the left operand of CMP. Reject every R11 destination, including a conditional write. RAX must be initialized at the end of the body. The checker permits a constant proposal that ignores the snapshot. It cannot certify the purpose of the computation.

The fixed 30-byte suffix begins at T. Carry branches target T+18. Rejections target T+24. Displacements are relative to the next instruction. The whole stream fits in 128 bytes. At most 38 body instructions, one entry instruction and five exit instructions execute on a path.

```text
49 93               xchg rax, r11
f0 4d 0f b1 19      lock cmpxchg [r9], r11
75 03               jne T+12
31 c0 c3            xor eax, eax  / ret
b8 27 00 00 00 c3   mov eax, 39   / ret
b8 21 00 00 00 c3   mov eax, 33   / ret
b8 25 00 00 00 c3   mov eax, 37   / ret
```

The exchange puts the initial snapshot in RAX and the proposal in R11. The locked comparison tests the word against RAX and replaces it with R11 on equality. The branch uses the zero flag directly.

## Interpretation

For [claim](examples/claim.emx), RCX is an unsigned increment and RDX is the inclusive cap. R8 is ignored. Given snapshot S, compute the mathematical sum U = S + RCX. The first applicable row determines the result.

| Condition | EAX | Effect attributable to this call |
|---|---:|---|
| U exceeds the u64 range | 33 | Failure on the initial snapshot |
| U exceeds RDX | 37 | Rejection on the initial snapshot |
| Word at comparison differs from S | 39 | Conflict, no logical update |
| Word at comparison equals S | 0 | Atomically store U |

An early error describes the value at the load. It can already be stale at return. A conflict describes two different observed values and is a distinct outcome of this **attempt** API. It is not an arithmetic rejection. Another caller can change the word at any time between events. Equality permits A → B → A. Use a different protocol if version history matters.

With a common cap and only these increments, the final word equals the initial word plus the sum of the successful increments. The cap holds if the initial word fits. This is specific to `claim`. Other checked functions can decrease the word or compute unrelated results. No guarantee extends to a second word, a queue, object lifetime, publication of unrelated data, a transaction, starvation freedom or a time limit.

## Where the host takes over

[The desktop host](../../desktop/concurrency/README.md) schedules work, applies backpressure, cancels cooperatively and joins before reuse. A host loop can amortize transitions while preserving one comparison per increment. A larger increment changes visibility. [The measurements](../../bench/x64/concurrency.md) separate those choices.

This profile has no callable host table, indirect branch or loop. On [Windows x64](https://learn.microsoft.com/en-us/cpp/build/exception-handling-x64?view=msvc-170), even a direct call changes stack and unwind obligations. A checked target address alone gives no bound on its effects or reentrancy. A counted loop would need a protected counter, verified instruction targets and a whole-path execution bound.

A reserved base and guard pages also require offset confinement and host mapping guarantees. [Native Client's x86-64 design](https://research.google/pubs/adapting-software-fault-isolation-to-contemporary-cpu-architectures/) and the [Linux BPF verifier](https://docs.kernel.org/bpf/verifier.html) address broader memory and control-flow problems. The one-word restriction avoids variable addressing altogether. The resulting checks do not provide a general sandbox.

[Tests and assumptions](verification.md#shared-updates) · [Native guide](README.md)
