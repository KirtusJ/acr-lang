# Emperor OS • Rook 02 and Rook Scientific RC-02

Rook is a small BIOS-booted guest for a single x86-64 virtual CPU. Rook 02 runs three timer-driven tasks and shows each dispatch. Scientific adds an interactive calculator with 160 fixed forms and a sequence builder. Both use Emperor Core and two native Emperor x86-64 functions. Everything the guest runs is on the disk.

## Start a guest

Run these commands at the repository root with Python 3.10+ and QEMU x86-64 with SeaBIOS. If the disks are missing, [build them](#build-from-source) first.

~~~powershell
python systems/rook/run.py 02
python systems/rook/run.py scientific
~~~

The launcher checks the local disk against its build manifest, copies it into a temporary directory and starts QEMU with snapshot writes and no network adapter. Use **one command at a time**. Click the VGA window to type. Close it to end the emulator.

- Add `--board q35` to choose Q35. The default is the PC board.
- Supply `--qemu PATH` for a standalone executable and `--fw DIRECTORY` for a separate SeaBIOS and VGA ROM directory.
- Add `--serial` for terminal input instead of the VGA window. Type one key at a time. Rapid pastes can overrun this console. Use Ctrl+C to end the emulator.

To start a disk directly with an installed QEMU, run the following command. Change `rook-scientific` to `rook-02` for the scheduler alone. Keep the virtual serial port present because the guest polls it alongside the keyboard.

~~~powershell
qemu-system-x86_64 -machine pc,accel=tcg -cpu qemu64 -m 16M -smp 1 -nic none -no-user-config -monitor none -no-reboot -no-shutdown -serial null -drive file=out/rook-scientific/Rook.img,format=raw,if=ide,snapshot=on
~~~

These experimental disks target disposable virtual machines. They have no installer, filesystem, persistent user data or tested physical-device path.

## Read the task trace

Each row uses hexadecimal bytes. `IR` counts delivered timer interrupts modulo 256. `JB` selects the source (00), sink (01), beacon (02), idle (03) or halt (04). `ER` is the task status. The occupied flag `FL` distinguishes an empty channel from a message `MS` whose value is zero. `TX` counts successful sends, `RX` accumulates their XOR and `HB` is the heartbeat. `QM` records quarantined jobs and `PS` shows whether the scheduler is paused.

| Key | What to look for |
|---|---|
| **f** | The next source invocation gets one step too few. ER reaches 20. QM becomes 01 on the next turn. TX and RX freeze while HB advances. |
| **p** | Pause or resume. While paused, IR advances and the dispatcher chooses idle. |
| **r** | Clear quarantine and any pending fault. Resume separately if paused. A fresh failure takes priority. |
| **h** | Stop scheduling. HALTED means the guest CPU stopped. Close QEMU separately. |
| **c** | Open the calculator on Scientific. Tasks continue in the background unless paused. |

## Try Rook Scientific

Press **c**, then choose a two-digit group. Groups 01 through 16 take one more tool digit. Type each number separately and press Enter. The [tool index](scientific/TOOLS.md) gives the field order and an example for every form.

| Choose | Enter one field at a time | Expected result |
|---|---|---|
| 012 | 6, 7 | 42 |
| 010 | 18446744073709551615, 1 | Integer range error, previous answer retained |
| 17 | 13, then 2, 3, 4 | (2 + 3) × 4 = 20 |
| 161 | 2, 3, 4 | 2 + 3 × 4 = 14 |
| 062 | 3, 4, 1, −2 | 11 − 2i |
| 081 | 1, 2, 5 | −1 + 2i and −1 − 2i |
| 113 | 3 for count, then 1, 2, 3 | Sample standard deviation 1 |

Group 17 accepts one to eight digits before asking for operands. The digits 1 through 8 select addition, subtraction, multiplication, division, power, nth root, percent and hypotenuse. Press Enter to finish the plan. Each step combines the preceding value with the next operand.

- Backspace edits a field. **b** in an empty field revisits the previous operand. Esc goes back a level and eventually returns to the trace. After a result, **r** repeats the form and **h** returns home.
- Enter **a** for the first answer, **i** for the second, **m** for memory, **p** for pi or **e** for Euler's number. **s** saves the first answer. At home, **l** loads memory, **z** clears it and **d** toggles degrees and radians. Group 07 always uses radians.
- Use an optional minus, digits and at most one decimal point. Fields hold 32 characters and the digits without the point must fit an unsigned 64-bit integer. Binary and octal inputs use raw digits. Registers last for one session.
- Group 01 uses checked unsigned integers with floor division. The scientific path uses x87 extended precision and displays up to 12 significant digits. Inputs near singularities, branches and cancellation need particular care. Results are limited to zero or a magnitude between approximately 10⁻¹⁰⁰ and 10¹⁰⁰. Samples have 2–10 entries or pairs. Counting functions accept at most 100, factorial at most 69. Base operations use 32-bit unsigned words. Calculus forms evaluate the listed polynomials.

## Build from source

On Windows x64 with LLVM Clang and LLD on PATH, build the [native assembler](../../native/x64/README.md) once, then build both guests.

~~~powershell
.\native\x64\build.cmd
python systems/rook/build.py
python systems/rook/test.py --full
~~~

The builder accepts `--clang PATH`, `--lld PATH` and `--emx PATH`. For Clang bundled with Zig and the LLD bundled with Rust, use an existing `out/emx.exe` and run

~~~powershell
python systems/rook/build.py --zig zig --lld rust-lld --emx out/emx.exe
python systems/rook/test.py --qemu qemu-system-x86_64 --full
~~~

The test command also accepts `--fw DIRECTORY`. The Windows build reassembles both native streams and checks them against the repository binaries. Without a Windows assembler on other hosts the builder uses those pinned streams directly. The boot checks run in either case. No Python packages are needed.

Both `out/rook-02/` and `out/rook-scientific/` contain a 1 MiB `Rook.img`, the 512-byte boot sector, linked payload, generated Core images and SHA-256 manifest. The small disks from the earlier experiments could fail at firmware startup on Q35. Both builds now include zero padding so the PC and Q35 use identical media for each guest. The builder decodes both BIOS packets and reconstructs the payload across the 64 KiB boundary. The `controls/` subdirectory holds deliberately altered test disks.

## What runs

1. [Boot code](boot.s) loads sectors 1–64 and 65–127, enters protected mode and then long mode. It maps the low 2 MiB and enables supervisor write protection. The linked payload occupies read-only pages from 0x8000 through 0x17fff. Writable static state starts at 0x20000. [Startup](start.s) initializes the stack and x87.
2. The [executive](02/executive.c) runs the [independent native checker](../../native/x64/check.s) on the actual linked `claim` and `sum` entries before dispatch. The checker enforces the corresponding shared and private byte contracts. It cannot establish mathematical intent. The bootloader, executive, engine and hardware remain trusted.
3. IRQ0 increments a counter. Each active turn invokes the [Core engine](../../engine/compact.s) on the [policy and task images](02/programs.py). The policy sees cursor, channel occupancy, heartbeat delay, pause, quarantine, prior failure and command. The executive validates a proposed job before entry and checks failure outputs before continuing. The policy gets 139 steps and a task gets at most 9. Foreground work and native code lie outside those budgets.
4. For a producer or heartbeat increment, the private [sum](../../native/x64/examples/sum.emx) must agree with Core modulo 256. A successful producer must then [claim](../../native/x64/examples/claim.emx) the single occupied slot before updating its private state or message. Failure stops dispatch. Only the sink clears the slot. This guest has a single dispatcher and no interrupt consumer. Atomic admission alone provides no multi-CPU message protocol.
5. The Scientific [Core services](scientific/calculator.py) validate field syntax, guide input, admit step sequences and calculate exact unsigned results. Exact addition also checks the native sum status and value. The [console](scientific/console.inc) verifies all 20 exact digits before updating answer registers. The [scientific extension](scientific/science.inc) implements real, complex, matrix and statistical operations in freestanding C using x87.

## Verify a build

[Recorded measurements](verification.md) include disk fingerprints, virtual hardware, calculator coverage and the limits of the checks.

The default test boots both boards from temporary snapshots with no network adapter. It checks serial commands, PS/2 input, write protection, live VGA captures, quarantine and recovery. Separate PC boots exercise 780 scheduler turns, a masked timer, synthetic dirty output, a full channel, malformed native functions, an invalid policy, forbidden dispatches and incorrect Core replies. The tests leave serial records, QMP responses and VGA captures in each output's `logs/` directory.

The `--full` option additionally compares all 160 menu routes with [reference vectors](scientific/vectors.py) and runs 525 more numerical and domain cases on the virtual PC. The sampled numerical threshold is absolute error divided by max(1, absolute reference) at most 2 × 10⁻⁸. These samples give no precision guarantee for other inputs.

## Source history

The scheduler, emitter and executive derive from `experiments/rook-02` at `04ec04e3a717533f8a9fe9d44199b0f8c6592f48`. The split loader, startup, calculator, tool index and test vectors derive from `experiments/rook-calc` at `ee0be1076dc1e037736d8d6d844e9a20100752fb`. Both are from Kirtus Justus's Emperor repository. This adaptation shares the scheduler and loader, uses the current repository engine, adds the native checks and rebuilds the disks locally. The [repository license](../../LICENSE) applies.
