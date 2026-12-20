# Emperor OS • Rook 02

Rook is a single-CPU, timer-driven experiment in running a kernel policy and restartable tasks in Emperor Lang. It boots directly through a virtual PC BIOS. No host interpreter, Python runtime or filesystem is needed in the guest.

## Revision 02

The [review response](Rook-ACR.md) covers the ABI, protected-mode transition, failure-output checks and dispatch vetoes. All four Emperor images retain their EK-01 bytes. This experiment has no Arcade dependency. From the repository, work in `experiments/rook-02`. Run `python3 package.py` to export a separate `Rook-02.zip` with the five tested assembly sources, disk, controls, tests and original logs. The unpacked archive builds outside the repository.

## Boot the supplied image

Use QEMU x86-64 with its PC BIOS. Run in a disposable VM only. No drive installation or firmware changes are needed.

- On Linux, use `sh run.sh` for the serial console. Set QEMU to an absolute executable path if needed. Ctrl+C ends the emulator.
- On Windows with QEMU installed, try `Run-Rook.cmd` from the extracted folder. This convenience launcher was not tested on Windows. Close the VM window to exit.
- For a VGA window plus serial output, run this command in the extracted directory.

```sh
qemu-system-x86_64 -machine pc,accel=tcg -cpu qemu64 -m 16M -smp 1 -nic none -monitor none -no-reboot -no-shutdown -serial stdio -drive file=Rook.img,format=raw,if=ide,snapshot=on
```

Use the PC machine for the 8 KiB image. The tested Q35 BIOS rejected that small disk. For Q35 create a copy with `cp Rook.img q35.img && truncate -s 1M q35.img`, switch pc to q35 and use q35.img. The extra bytes are all zeros.

## First experiment

Let the first few rows appear. Input is one lowercase character, no Enter needed. COM1 and translated PS/2 scancodes are polled once per scheduling turn.

| Key | Expected observation |
|---|---|
| f | Arm a one-shot budget failure for the next producer. ER becomes 20 in hex. On the next turn QM becomes 01. TX and RX freeze while HB continues. |
| p | Toggle pause. Only idle rows appear while paused. IRQs continue. |
| r | Clear quarantine and any pending injection. Resume separately if paused. A newly reported failure wins over simultaneous recovery. |
| h | Stop scheduling and halt the virtual CPU. End the QEMU process separately. |

All values are hex. IR is the low byte of the delivered IRQ count, JB the job, ER its Emperor status. FL distinguishes a full mailbox from an empty one even when MS (message) is zero. TX is the producer counter, RX the cumulative XOR, HB the heartbeat counter, QM the quarantine mask and PS the pause flag. Jobs 00 through 04 are source, sink, beacon, idle and halt.

## Build and replay

Use Linux x86-64, Python 3.10+, GCC, GNU binutils and QEMU with SeaBIOS. No pip dependencies. Run in the experiment directory or a fresh extracted archive. The tests regenerate the images and place new logs under replay/. The recorded evidence/ stays intact.

```sh
sha256sum -c SHA256SUMS
sh verify.sh
```

Use `sh build.sh` for only the BIOS disk. The verification script also builds the IRQ-masked and deliberately dirty controls, tests the Linux host bridge, inspects disassembly and launches eleven disposable guests including the small-disk probe. QMP uses local named pipes. Read replay/report.txt after a successful run. Compare the results with evidence/report.txt. Command timing may change individual rows. Toolchain versions may change binary hashes.

## Inside one turn

1. boot.s reads 15 sectors after the boot record. It installs a GDT and an identity-mapped 2 MiB page, then passes through a 32-bit protected-mode code segment into x86-64 long mode. start.s initializes a stack and clears the static memory region. The saved state persists between invocations.
2. executive.c installs IRQ0 at vector 32. The PIT wakes a halted CPU. The interrupt increments a counter, acknowledges the PIC and returns. Long turns can coalesce ticks. This is cooperative dispatch, without task preemption.
3. policy.emp takes seven bytes in order — cursor, mailbox occupancy, heartbeat delay, pause, quarantine mask, prior failed job plus one or zero, and input command. It returns a scalar job ID plus the first five updated state bytes. A cyclic scan chooses eligible work, skipping quarantined slots. A scheduled beacon reloads a delay of three active turns. An idle scan leaves the cursor unchanged.
4. The selected task gets two bytes, its own previous value and an optional message. source.emp and beacon.emp are identical increment programs with distinct state. sink.emp XORs its previous value with the message. All three return a byte both as scalar and staged payload. The native layer checks success and response shape before committing the task result. Only the source publishes to the channel. Only the sink empties it.
5. The console shows the committed state. A trapped task produces a failure input on the next turn. The native veto checks the returned state before copying it. Both policy and task calls run with maskable interrupts disabled. On failure the guest checks length, scalar and all 256 public output bytes. A failed policy stops the executive. There is no automatic restart of invalid policy code.

The assembly in engine/ comes from KirtusJ/emperor-lang commit 1113234dab1040f1611bd81a7e5d60953780954e. programs.py and emit.py generate this experiment's Profile 1 cells. See Rook-ACR.md for the examination and limits.
