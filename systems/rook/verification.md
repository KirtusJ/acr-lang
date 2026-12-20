# Rook boot and execution checks

Both disk images rebuilt with identical bytes from a separate source export on Windows x64. The build used Zig 0.13.0 for Clang and Rust's LLD 23.1.5. The trial used QEMU 11.1.0 with TCG, SeaBIOS, one qemu64 CPU, 16 MiB RAM and no network device.

| Guest | Boot sector | Payload | Disk | Disk SHA-256 |
|---|---:|---:|---:|---|
| Rook 02 | 512 B | 7,045 B | 1 MiB | `4dc592ff353b98703d5f38862880726e52b840f374d9a89b2ce908ae2c103ba5` |
| Rook Scientific | 512 B | 43,132 B | 1 MiB | `683a453ee129ffff1eebbcd7e51d4a879e4110de320f0d472aac3844d81930f2` |

The [test driver](test.py) runs the following checks. The [console report](results.txt) identifies the disks. Reproduce the trials using the [build guide](README.md#build-from-source).

| Claim under test | Challenge and observation | Limit |
|---|---|---|
| Both boards can start the same disk | PC and Q35 reached the task trace on each image. Serial input, PS/2 input, VGA output and halt worked. | The image includes padding for firmware compatibility. No physical board was tested. |
| The processor protects the checked bytes | The live monitor reported 64-bit code, CR0.WP set and the 64 KiB payload mapping read-only. Altered claim and sum streams stopped at admission. | A privileged executive could change the mappings. No user/kernel isolation is implied. |
| The scheduler handles failure | Injected faults, stale output, a full slot and a valid but incorrect increment exercised separate failure paths. The normal scheduler also ran for 780 checked turns per variant. | The dispatcher is single-threaded. Slot reservation cannot by itself publish a complete message to a concurrent reader. |
| Calculator responses agree with the references | All 160 routes and 525 additional numerical and domain cases passed on the PC guest. Maximum absolute error divided by max(1, absolute reference) was 8.143 × 10⁻¹⁰. Incorrect sum and malformed output cases preserved the previous answer. | The controls and references share definitions with the implementation. No uniform accuracy bound follows. |

The [QEMU invocation manual](https://www.qemu.org/docs/master/system/invocation.html) describes the machine, network and drive options used by the [launcher](vm.py). See the [Intel system programming manuals](https://www.intel.com/content/www/us/en/developer/articles/technical/intel-sdm.html) for supervisor write protection and paging semantics.
