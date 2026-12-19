# Engine changes after B5

This experiment is separate from the caller and the scheduler changes. Preserve the B5 engine as reference. Require equality with its assembled bytes in the reference slot. No change to published instruction semantics or the 16-byte alignment contract is proposed.

## Hypotheses

1. Legal header checks can precede the first private-area clear. Expect this to help rejection before the preflight loop. The B3 case called early_reject has a valid header and a bad destination field in the first cell. It reaches preflight and would still perform both clears. Test the two cases separately.
2. The six memory operations cost one ordinary cell for validation. Move them to the ordinary increment after all profile, opcode, field and placement checks. The increment must still reject excessive cost, including inside a skipped branch.
3. Test a dispatch tree against ordered comparisons. Keep register reads, masks, operand order and fault priority. Expect improvements for repeated late opcodes, and possible losses on early, predictable instructions.
4. Separate the effect of mailbox placement from byte changes. An association between latency and address modulo 32 alone cannot identify a particular instruction. Compare equal-work entry-clear variants with identical code positions, change the placement of one mailbox while holding the entry address fixed, and include duplicate text at distinct addresses. Hold instruction bytes and mailbox fixed for the identity control when possible.

## Controls and outcomes

Test each change alone and a combined build. Also try reducing the early initialization range with delayed initialization of storage used only at execution. All paths must retain the final clear. Use originally nonzero memory, overlapping registers, valid and malformed inputs, budget limits, skipped controls and traps. Refuse comparison of a failing build. Include a deliberate error in validation cost as a test of the checks. Rerun useful variants under PCP-OS before considering changes to the published path.

Use repeated warm batches in shuffled order with balanced code addresses and the same mailbox per pair. Report the median paired ratio of elapsed times and dispersion including placement variation. Include the cost of validation. Use representative grid, policy or application operations alongside artificial mixes. Include an early-opcode workload, direct scratch or output operations, a long computation and invalid inputs. A ratio below one means less elapsed time in the candidate. Treat measurements as local to this host and harness. Report all tested variants including regressions. No speed inference from interpreter steps alone. No performance claim for physical firmware or QEMU from Windows timings.

Keep baseline integration decisions separate from this experiment. Requiring an additional profile for an operation that can already be expressed needs evidence of benefit beyond a weak encoding of the example.
