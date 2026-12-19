# Decoder replication

The test target is the standalone Rust evaluator. Its baseline source digest begins with 9ffd6fce. The source with a single checked eight-byte window begins with 0673b20a. See [the change and its limits](README.md).

An independent rerun of the four scripts matched every solver outcome, trial count and emulated instruction count. The first rerun differed in one ELF digest. A source path in the overflow-checking Rust build changed the size of the read-only data section by eight bytes. Relative references in the code differed as well. With the two source paths, the original hashes were

```text
8950414bcc4a5d9e17052d33ce7247f90dab6f40f62ca409cd1f7bca1ee953d9
a30e8639f3170f81fdecef1eedbc49f72e9be17d7dd08eb94b7f1b2606140356
```

With [Rust source path remapping](https://doc.rust-lang.org/rustc/remap-source-paths.html) to a single dot, both builds gave the same 40,832 bytes, digest `c787dceda14c72bd3565133aa2b63f7d95c9f7c3357c9a482e9c207378e455bc`. The [differential report](evidence/differential.json) uses that remapping. The other three ELF digests were unchanged. A deliberately wrong evaluator disagreed on 1,080 of 1,282 edge requests. This is evidence that the tests detect that particular error. It does not establish coverage of all decoder errors.

The solver checks concern the indexing formulas. The emulation measures instruction counts under a fixed compiler configuration, not processor time. Neither supplies a compiler-correctness guarantee.
