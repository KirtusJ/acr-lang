# Rook 02 and three Profile 1 alternatives

[Proposal](https://github.com/KirtusJ/emperor-lang/pull/4) · [Independent checks requested](https://github.com/KirtusJ/emperor-lang/pull/4#issuecomment-7865411046) · [Results](../evidence/rook/) · [Programs](../examples/schedule/)

**Disposition.** The pinned experiment boots and its guard rejects the three specified bad decisions. Keep the firmware limitation and distinguish scheduling policy from guard obligations. Amend the rollover test. This work leaves the proposal unmerged and both Emperor profiles unchanged.

## Assembly and operating environment

At revision `04ec04e3a717533f8a9fe9d44199b0f8c6592f48`, we compiled the assembly and C using the submitted four images, independently of the generator. A disposable offline Linux QEMU guest used Debian GCC 14.2.0-19 and binutils 2.44. Package and kernel digests came from the signed Debian 13.8 release metadata, checked against the [Debian signing keys](https://ftp-master.debian.org/keys.html). The 512-byte boot sector and 5,480-byte payload padded to 8,192 bytes reproduced the submitted disk byte for byte. SHA-256 was `a170295cf9f3ccba36b3bca0ee20dc418fcf98782f8ee20fa671cc4f8aea0d6c`. The independent rebuild did not include a check of the earlier EK-01 source or attribution of the 240-byte difference to particular protections.

We ran the [second harness](../tests/rook_vm.py) with Windows-hosted QEMU 11.1.0 TCG and Debian SeaBIOS 1.16.3-2. On the virtual PC the small disk works. On Q35 the firmware reported that it could not read the small disk. Padding to 1 MiB let the same kernel boot. Both working configurations showed dispatch, starvation, task exclusion, continuing heartbeat, pause, resume, recovery and halt over serial. The interactive PS/2 path was outside our replay. See [the captured lines](../evidence/rook/serial.json).

Disassembly placed CLI at 0x8193, the call to 0x8645 at 0x819d and STI at 0x81a2. The waiting sequence at 0x8332 was STI, HLT, CLI. Only the timer has a handler here. The interrupt mask is a local assumption about the supported interrupt source. It provides no general exception handling, timing bound, protection between tasks or physical hardware assurance. The policy and job budgets count fetched cells. They omit validation, memory clearing, the surrounding C and device operations. Multiple timer events can coalesce.

## Independent checks

- Source starvation produced status 32 and left message and task state unchanged. The deliberately dirty build then exposed a synthetic post-return change in output byte 255. The stop in that build demonstrates the observer responding to contamination. The unaltered engine did not exhibit that leak.
- Disabling the timer produced no rows during the observation window. Invalid policy stopped with status 9. Empty-sink and full-source controls stopped with zero and one prior task entries respectively. The false exclusion mask stopped after the failed producer and before another task entry.
- The submitted [rollover test](https://github.com/KirtusJ/emperor-lang/blob/04ec04e3a717533f8a9fe9d44199b0f8c6592f48/experiments/rook-02/trials.py#L100-L114) uses a raw line count before iterating over up to 780 parsed records. A malformed last row can go missing without changing the raw count. The submitted trace contains the rows. Our new run checked exactly 780, including sending and consuming a zero after rollover. Removing or damaging the last row failed our replay. Check line count and shape separately.
- A valid zero-scan policy stayed idle for twelve observations. A second control initialized the selected job to beacon and changed its cooldown reset to zero. Twelve consecutive beacon entries passed the guard, excluding both queue jobs. Checking a proposal against the **previous** cooldown and range-checking its successor does not enforce spacing. Enforce the next cooldown relation too if this is an executive guarantee. Even that would leave fairness open.

## How many instructions require a new profile?

An OpenAI guest collaborator proposed pooling and conditional selection. We encoded those ideas and a third variant, and checked the actual binaries against an independent cyclic-distance rule. The 39 literal loads in the submitted program are real. They represent twelve distinct values, including zero.

| Policy | Cells | Literal loads | Bound | Actual range | Total cells fetched | Kernel payload in bytes |
|---|---:|---:|---:|---:|---:|---:|
| Submitted | 117 | 39 | 139 | 67–127 | 36,736,704 | 5,480 |
| Pool | 93 | 11 | 115 | 50–105 | 28,875,840 | 5,288 |
| Select | 82 | 11 | 100 | 54–100 | 29,594,976 | 5,208 |
| Shift | 75 | 11 | 93 | 48–93 | 27,137,760 | 5,144 |

Each total covers all 393,216 combinations of valid fields and all 256 command bytes, weighted equally. This distribution is a census, not a traffic model. Each policy also trapped on 1,513 single-field violations with other fields zero. The three jobs ran on every pair of byte arguments at the executive budget and one cell short of the actual return. My initial oracle wrongly expected the sink to take nine steps. It takes eight. The other jobs take nine. The corrected 393,216 job calls passed.

The [independent harness](../tests/rook.py) compares the scalar and five published bytes under sufficient fuel. The model also checks invalid fields and samples. In PCP-OS we ran 87, 58, 34 and 24 policy requests respectively, including one for each reached job and step-count pair. We checked full replies. The three replacement disks also completed the PC serial recovery scenario. These programs differ in bytes, structural bounds, step counts, fault offsets and behavior with limited budgets. They are alternatives under the stated application contract. None is a transparent optimization for arbitrary callers observing the entire mailbox.

The smallest tested program saves 336 payload bytes. It leaves the padded disk size unchanged. This example alone provides weak support for new immediate opcodes. Compactness, work and time need separate comparisons. In particular Select fetches more cells in total than Pool despite occupying fewer bytes. Whether a bounded break or static call improves other programs remains a separate question.

## Reproduction

Fetch the pinned proposal into the object store. Build B5 per its [guide](B5.md). Use the following commands with the same assembler and linker versions as for B5.

```text
git fetch origin refs/pull/4/head
python -O tools/build.py
python -O tests/rook.py --all
python -O tests/rook.py --work PATH_TO_WORK
```

For a separate boot replay, use a disposable Debian build directory with the pinned engine and experiments/rook-02 tree. Use the commands in [build.sh](https://github.com/KirtusJ/emperor-lang/blob/04ec04e3a717533f8a9fe9d44199b0f8c6592f48/experiments/rook-02/build.sh) starting at the first assembler invocation. Preserve the supplied images. Build norm.img with the ordinary flags, masked.img with -DMASK_TIMER and dirty.img with -DTEST_DIRTY_OUTPUT. Save Rook.img under the appropriate name after each build. For each optional alternative replace only policy.emp with the corresponding file and repeat the ordinary build including recalculation of POLICY_SIZE. Name the disk pool.img, select.img or shift.img. The harness checks exact disk digests before starting the emulator.

```text
python -O tests/rook_vm.py --qemu QEMU_EXE --fw SEABIOS_DIR --disks IMAGE_DIR --variants
```

Omit --variants for just the original and its controls. Use only temporary disks in an isolated emulator. The logs record observations from this setup. Different firmware can produce a different small-disk outcome.
