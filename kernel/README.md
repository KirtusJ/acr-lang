# Cooperative scheduling in a virtual machine

This example runs the same workload in a PCP-OS process and in a dedicated QEMU guest after UEFI boot services end. The [scheduler](../examples/cursor.emp), two computations and a deliberate failure are ordinary Emperor programs. The [assembly executive](cycle.inc) owns the memory, calls the engine, handles failed jobs and emits trace records. Emperor has no instruction that writes to a device.

Eight slots receive ready bits and a starting position. The scheduler chooses the next ready slot in cyclic order. A [separate oracle](../tests/policy.py) minimizes modular distance. A selection proves neither fairness under arbitrary arrivals nor a bound on elapsed time.

## Running the checks

Use an x86-64 Windows checkout with Clang, LLD and Python 3.11 or later. Run the following from the repository root.

```text
python -O tools/build.py
python -O tests/policy.py --full
python -O tools/cycle.py --compact
python -O tests/receipt2.py --compact --rebuilt
```

The build and receipt check need no physical firmware access. [Guest setup](../pcpos/README.md) describes the optional virtual machine. Use disposable images. This fixture is for a virtual PC only.

## Boundary of the experiment

The [UEFI entry](firmware.s) requests a memory map and calls ExitBootServices. After a successful handoff it disables maskable interrupts, switches to a static stack and emits debug output through emulator ports. The [process entry](../pcpos/cycle.s) uses the PCP-OS Research interface. The two paths share the engine and programs. Both depend on the configured emulator, memory mappings and host.

There is no preemption, general task isolation, hardware driver stack or recovery from processor faults. No part of the experiment establishes fitness for deployment as an operating system.
