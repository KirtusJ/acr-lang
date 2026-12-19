# AL-01 · Direct execution and scheduling experiment

The question for B2 is whether the existing language can carry an operational kernel decision without relying on a host runtime. The experiment uses the B1 contract unchanged. A separate investigation compares machine implementations. Avoid coupling a new kernel policy to a new engine until the behavior of each can be challenged separately.

## Proposed test

1. A three-byte input describes the first slot to inspect (0–7), a ready bitmap and an excluded bitmap. Scan cyclically. Return the earliest ready slot that is not excluded, or 8 when no slot is available. Publish the next cursor and the eligible mask. A bad initial cursor traps 37 even on an idle queue. The cursor advances past a selected slot. It is unchanged on idle.
2. Test all 524288 well-formed inputs against a separate definition. Check every invalid cursor on representative empty and occupied states. Reject a mask-only implementation that forgets exclusion, and a scheduler that moves the cursor on idle.
3. In a disposable, offline QEMU PC, try exiting UEFI boot services and scheduling fixed jobs with the same program. In the absence of a live OS, a small assembly layer will own the virtual machine interface, memory, job descriptors and the final decision to use bounded outputs. Require a trace of choices and results. Include an idle round, a successful task, a budget failure and an error after staging output. Detect a deliberately faulty decision before dispatch.
4. Use a corresponding PCP-OS test. Distinguish execution after the firmware handoff from an application run inside an existing guest OS. No change to the host's boot state is authorized by this experiment or required for it.

## What would defeat this attempt

An unexpected choice, a repeated excluded job, partial publication after failure, a missing exit marker, input-dependent behavior outside the contract or a proof requiring a hidden operating system defeats the corresponding claim. A timeout or a missing firmware dependency is inconclusive on the language. Even success would demonstrate a cooperative decision in a test executive. There is no proposed claim of preemption, interrupt safety, real-time performance, independent address spaces, certified hardware behavior or a whole operating system written in ACR Lang.

## Grounding

[UEFI 2.10 system tables](https://uefi.org/specs/UEFI/2.10/04_EFI_System_Table.html) and [boot services](https://uefi.org/specs/UEFI/2.10/07_Services_Boot_Services.html) specify the memory-map key and the conditions for leaving boot services. [QEMU invocation](https://www.qemu.org/docs/master/system/invocation.html) and its [test exit device](https://github.com/qemu/qemu/blob/master/hw/misc/debugexit.c) define emulator-specific facilities. I/O to such ports belongs only in the designated emulator. No device or raw disk on the host is a test target.
