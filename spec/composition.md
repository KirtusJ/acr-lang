# Resource accounting across calls

The language limits one invocation. An application that uses several invocations must account for the entire job and decide when to publish the results. The [two-stage file adapter](../cmd/empflow.md) gives one synchronous example.

## Budget accounting

For calls indexed by i, keep initial cell credit G and a separate finite attempt allowance A. Charge one attempt before every invocation. Require the offered budget to be at most the remaining global credit and the profile limit. A trusted adapter must check that the reported spend does not exceed the offer. Deduct the spend on failures as well as successes. On missing or invalid replies, stop and conservatively retain the entire reservation as spent. Never retry on a missing reply without a separate recovery protocol.

This gives a bound on fetched Emperor cells and invocations. Even a stream of malformed requests must stop by A calls. Concurrent calls require disjoint reservations before dispatch. Record memory, validation, external I/O, retained output and elapsed time independently. A blocking operation need not return within any number of Emperor cells.

At a stage boundary identify the input snapshot, exact length, invocation, successor state and owner of effects. A retry is safe only with an appropriate idempotence or deduplication contract. A cancellation request alone cannot establish that a previous write has released its buffer. If output is staged until a final check, include its storage and failure policy. If output is visible incrementally, specify the committed prefix.

## Current limits

The present instruction count, fixed scratch area, bounded control, x86-64 entry interface and fixed mailbox each constrain different workloads. Larger applications also need inspectable interfaces, data provenance, backpressure, resource admission, reproducible tests, versioning and a way to diagnose the failing stage. Splitting a large computation into calls can merely move these obligations to the caller. Keep the option of an extended profile open while preserving the small profile for uses that benefit from it.
