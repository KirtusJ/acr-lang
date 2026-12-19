# Measurement plan

## Validator decision

The instruction-count comparison suggested a gain concentrated on long, straight programs. That observation was available before the native trial. The candidate is 2325 bytes, compared with B1's 2296 bytes. The label compact refers to the four-byte predicate entries compared with eight in Fable's first experiment. The engine as a whole grew.

Test both on the same Windows host through one x64 batch entry point. Time a warmed, repeated call with full validation, identical image, budget, data, zeroing and result handling on every invocation. Pair batches by workload and randomize order. Record all paired times and the order. Report median ratios within workloads. Verify result bytes before and after a batch, and the sum of reported steps. Fixed inputs permit warm caches and predictable branches. Counts and last values cannot rule out compensating errors. Separate correctness campaigns remain necessary.

A useful change must preserve all observed results and demonstrate a reproducible reduction for the 1024-cell profiles. Treat any reproducible regression of more than 5% on a representative short application as a reason to withhold general replacement. Repeat borderline findings with fresh process runs. Do not infer a universal winner from the average. If any result differs, stop the comparison and retain the old engine as the default.

## Cross-language comparisons

Use a matched algorithm and observable output, with a separately labeled option to permit compiler-specific optimizations. Compare ordinary C and Rust ahead-of-time compilation, ACR Lang and at least one deployed WebAssembly runtime. Account for the costs of image admission, language invocation, checking, fuel, output and host crossings. Identify the compiler, flags, architecture, execution environment and amortization assumptions. Include both typical and poor cases. Distinguish deployment byte counts from shared and resident memory costs. Give no numeric comparison to Rattle unless the toolchain or independently verifiable comparable artifacts are available.

Neon proposed a native-to-metered ratio of at least three on a fixed sorting network. The proposal compared a virtualized guest with a host runtime. The timebases and boundary costs make that prediction unsuitable as stated. A matched host comparison can test a revised prediction, with the change disclosed. Fable's counts treat repeated string instructions as individual emulator events. The numerical values therefore lack a direct conversion to time. A simulated CPU, a timing API and a structural W bound answer different questions.
