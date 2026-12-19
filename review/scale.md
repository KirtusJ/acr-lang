# Scaling review

The question is whether a larger task can be decomposed without losing its error, cost and correctness contracts. The two existing profiles remain unchanged while these alternatives are tested. None of the proposed tests alone establishes suitability for a deployment.

## Evidence required

| Concern | Test | What could defeat a favorable result |
|---|---|---|
| 256-byte input and output | Process real files larger than a single invocation. Measure application bytes, state traffic and time separately. Compare at multiple lengths and partitions. | A program silently loses a byte at a boundary, needs an unbounded join, or is dominated by per-call validation. |
| Composition | Bound the chain before use or enforce a decreasing shared budget. Count failed and repeated calls. Track logical progress, attempts, published bytes and host work separately. | A zero-step failure loops forever, a stage accepts stale state, or a caller applies output after failure. |
| Direct binary authorship | Preserve tasks, participant context, original bytes, malformed submissions, missing responses, edits and independent acceptance criteria. Compare raw bytes and field-oriented records separately. | Selected successful examples hide failures. A structurally valid answer computes the wrong quantity. |
| Implementation agreement | Give the normative profiles alone to a separate implementer. Compare all 288 result bytes across implementations on valid, invalid and boundary inputs. | The same example, decoder or helper library silently dictates all answers. A difference may expose ambiguity in the specification. |
| Meaning and authority | Test contracts for individual applications and negative controls. Keep trusted caller responsibilities explicit. | A well-formed, bounded program returns a false verdict. A caller mistakes that verdict for permission. |
| Future sizes | Measure whole-program and streaming alternatives before selecting a larger format. Account for indexing, memory layout, validation, compatibility and compiler/tool requirements. | A throughput gain requires a hidden copy, unchecked address or invalidation rule. |

## Budget accounting

For calls indexed by i, keep initial cell credit G and a separate finite attempt allowance A. Charge one attempt before every invocation. Require the offered budget to be at most the remaining global credit and the profile limit. A trusted adapter must check that the reported spend does not exceed the offer. Deduct the spend on failures as well as successes. On missing or invalid replies, stop and conservatively retain the entire reservation as spent. Never retry on a missing reply without a separate recovery protocol.

This gives a bound on fetched Emperor cells and invocations. Even a stream of malformed requests must stop by A calls. Concurrent calls require disjoint reservations before dispatch. Record memory, validation, external I/O, retained output and elapsed time independently. A blocking operation need not return within any number of Emperor cells.

At a stage boundary identify the input snapshot, exact length, invocation, successor state and owner of effects. A retry is safe only with an appropriate idempotence or deduplication contract. A cancellation request alone cannot establish that a previous write has released its buffer. If output is staged until a final check, include its storage and failure policy. If output is visible incrementally, specify the committed prefix.

## Current limits

The present instruction count, fixed scratch area, bounded control, x86-64 entry interface and fixed mailbox each constrain different workloads. Larger applications also need inspectable interfaces, data provenance, backpressure, resource admission, reproducible tests, versioning and a way to diagnose the failing stage. Splitting a large computation into calls can merely move these obligations to the caller. Keep the option of an extended profile open while preserving the small profile for uses that benefit from it.
