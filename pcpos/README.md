# PCP-OS execution

These assembly drivers run as guest programs in the x86-64 Research environment. Each test uses a disposable disk image under QEMU with networking disabled. The [boot helper](../tools/guest.py) checks the image and kernel identity, installs an ELF fixture in a copy of the disk and collects serial output. Review the helper and use trusted local tools.

| Driver | Observable result |
|---|---|
| [packer.s](packer.s) | Builds an image from a [binary recipe](../library/packer/README.md) in one mailbox, runs the product in a second and reports each reply |
| [Single image](run.s) | Complete return records over supplied inputs |
| [Stateful library](tally.s) | Every fragment inherits the previous state in the guest |
| [Two-stage stream](flow.s) | Aggregate, step credit and attempt counts, with final publication checks |
| [Construction](construct.s) | Generate, validate and use a program inside the guest |
| [Fixed-width records](fold.s) | Aggregate and credit across arbitrary batch boundaries, including a 1,048,600-byte test |
| [Rust](rust.s) | Exercise an assembly caller or an independent safe Rust implementation |
| [Scheduler](cycle.s) | Compare a process trace with a [firmware handoff](../kernel/README.md) |

## Local replay

Start with the [verification guide](../tests/README.md). Archived records are available without a live guest. Fresh boots require a separate Research installation. The command argument `--work` points at the directory containing `vm` and `tools/qemu`, not at the repository. The Python boot helper uses `pyfatfs`. It expects `vm/pcp-research.raw`, `vm/firmware/edk2-x86_64-code.fd`, `vm/firmware/edk2-i386-vars.fd` and `tools/qemu/qemu-system-x86_64.exe`. The optional `EMP_QEMU` environment variable selects the host QEMU executable. If unset, the helper accepts `ACR_QEMU` for compatibility. Neither variable selects a [review procedure](../spec/scope.md). The guest binaries have no Python dependency.

The boot helper requires these SHA-256 identities. Renaming a different disk or kernel does not make it compatible.

| Component | SHA-256 |
|---|---|
| Research disk | `3bb422053c4a5265e5bfdc8e191d8080234c77220bbfa1936af13b2ee599cf65` |
| Kernel | `52f8ab52fbb216fc765c845988a827635b3a1e351de36345b2e39ef0df485550` |

```powershell
python -O tools/build.py
.\cmd\build.cmd
python -O tests/flow.py --work C:\pcp-lab
python -O tests/fold.py --work C:\pcp-lab
```

Each stream test also needs the [Rust evaluator prerequisites](../reference/README.md). Run guest jobs serially from a trusted checkout. Several use the same temporary paths under `out`. If a rebuilt binary matches an archived digest, this confirms a byte comparison only. A fresh capture also needs a successful guest exit and all expected records. The host controls the disk, emulator, clock and observed output. It cannot authenticate its own execution independently.
