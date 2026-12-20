# EK-02 • Rook 02 review and replay

**Finding — supported in scope.** The 8 KiB PC image boots and sustains the EK-01 workload. Three valid but inconsistent policy variants were vetoed before the offending job ran. A separate test build caught contamination of the last public output byte after a budget trap. The small Q35 disk still failed at firmware entry.

## G1 • Question and basis

Can we retain the existing Emperor scheduler, task behavior and disk size while addressing the supplied EK-01 technical review? This is a follow-up to the original constructive ACR. Kirtus Justus’s ACR Core 1.0 governs, with Director Codex’s Astra Strategy 1.0.0. The same assistant implemented and checked this revision. Review suggestions are hypotheses to test. This is internal evidence.

The prior archive included build.sh. Its disk SHA-256 was `b01b9c60b18315601c29d099f1ec61beff9317d09aa99fc1d39b9839ad3ae330`. The five assembly files match [the repository basis](https://github.com/KirtusJ/emperor-lang/tree/1113234dab1040f1611bd81a7e5d60953780954e/engine). The guest uses the compact engine directly. The Linux bridge and Python run only in host checks. The guest environment was QEMU TCG with SeaBIOS. Physical hardware remains untested.

## G2 • What survived the review

The prior build already used `-mno-red-zone`, `-mgeneral-regs-only` and `-fno-strict-aliasing`. Those conditional compiler concerns were covered for that build. The new build retains them. Inspection found no vector or x87 register references in the linked disassembly. That check is specific to this build. The IRQ wait, pinned VGA header and four .emp files are unchanged in behavior. The sink and source have one channel with a separate occupancy flag.

## G3 • What could still fail

1. An IRQ could overlap an engine call outside the stated ABI assumptions.
2. The guest could accept zero metadata alongside stale public bytes.
3. A scheduler could produce a legal job number that violates occupancy, or silently drop a newly imposed exclusion. A veto trusting the policy's own mask would miss the latter.
4. An optimized host run could strip the assertions. A valid but idle policy could still defeat progress.

## G4 • Changes and discriminating tests

| Area | Change and evidence |
|---|---|
| Boot and IRQ0 | boot.s activates a 32-bit code segment with paging off before the long-mode transition. BIOS disk failure clears BX. Live addresses remain below 1 MiB, so no A20 mechanism was added. The typed IDT gate receives all address fields. The current link range exercises only low addresses. |
| ABI | executive.c uses a typed 16 KiB mailbox with compile-time offsets and size checks. CLI and STI bracket the only linked engine call. The caller enters with IF set. IRQ0 does not invoke the engine. Pending ticks may coalesce. No ISR reentrancy or timing guarantee follows. |
| Failure output | On every failed invocation the guest checks the scalar, length and entire 256-byte public buffer. The normal source trap retains the channel and task state. A test-only build writes output[255] after return and reaches LEAK STOP 20. This is synthetic contamination. It gives no direct observation of private staging bytes. |
| Dispatch | Before committing state, the executive checks ranges, occupancy, halt, pause, eligibility and the mask implied by prior state, command and failure. It counts calls just before entering a task. The counter is one byte and the veto runs are short. |
| Optimized host | native.py refuses execution under -O before loading the library. checks.py tests that refusal with a subprocess. |
| Budgets | The native caller now funds at most 139 policy cells and 9 job cells, previously 256 and 32. The injected producer gets 8. The 148-cell ceiling excludes native validation, hardware and console work. |

### Negative controls

| Trace in evidence/ | Observed outcome |
|---|---|
| empty-sink.txt | A forced sink on an empty channel stopped at zero task entries. |
| full-source.txt | The first source filled the channel. A second source was vetoed with one total entry. |
| mask-lie.txt | After starvation the policy returned a false zero quarantine mask. The count stopped at the failed task. |
| dirty.txt | The last public output byte alone triggered the leak guard on a trapped job. |
| masked.txt | No dispatch during the 650 ms observation after the header. |
| invalid.txt | Bad first opcode stopped policy execution with status 09. |
| idle.txt | A valid zero-count scan still produced idle turns. Guards do not guarantee useful progress. |
| wrap.txt | All 780 turns matched across byte rollover, including delivery of a zero message. |

## G5 • Judgment

The PC boot and 1 MiB padded Q35 boot both passed the trap, heartbeat, PS/2 pause, COM1 resume, recovery and halt sequence. The unpadded Q35 result is adverse and retained in q35-small.txt. Host comparisons covered 1,536 states across six representative command bytes, 65,536 sink pairs and 256 private inputs per increment instance. These are finite tests. The admission contract cannot establish correct scheduling, fairness, process isolation, real-time operation or CPU exception recovery.

The 952-byte policy contains 117 cells, exactly 39 constant loads and a structural bound of 139. The proposed Profile 2 size reduction is unmeasured. Removing all 39 constant cells alone would leave 78 cells before accounting for replacement instructions. No Profile 2 instructions or language changes were made.

## G6 • Delivery and limits

The 512-byte loader plus 5,480-byte payload total 5,992 bytes before padding, 240 bytes above EK-01. The disk is 8,192 bytes. BSS occupies 20,496 bytes. This excludes stack, paging structures and device memory. Only IRQ0 has an installed gate. One CPU and one privilege level are assumed. The Windows launcher remains untested. Use disposable VMs only.

The archive can be reproduced with package.py. The byte identity and test basis are in SHA256SUMS and evidence/report.txt. Reopen on any failed veto, new dispatch during the masked control, dirty output accepted after failure, or unexplained divergence of policy, channel or private state.
