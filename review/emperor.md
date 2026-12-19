# EM-01 · Emperor transition

## Commission and method

The owner requested the Emperor name and .emp convention, a clean repository, explicit QA and continued benchmarking and refinement. This is a focused change review within [AL-01](parent.md). It uses Astra ACR technique 1.0.0. ACR QA is selected for the transition only. No specialist-module functionality belongs in the runtime. This work is internal. The implementation and its assessment share authors and infrastructure. No claim of independent assurance, certification, or a measured benefit of QA itself is made.

The paired method sources for this review are the 12 November 2026 Enterprise reference packet, Core 1.0 descriptor `f15686b385002bf597c2625bc18e98a390531a21ce91f64bdb249f2fe04a86a7` and Quality Assurance 1.0 specification SHA-256 `a039818b002cc014dff23e297211692296c7f534f5503f319fdd293af9864f8c`. The [parent](parent.md) uses a different Core revision. That distinction matters to the scope of QA. Avoid inferring module compatibility from matching version numbers alone.

## G1 · Before changing the binary convention

At 8fb9a59 the public front page already names Emperor. The nine tracked programs still have the old extension. Four additional directly authored payloads have been checked locally. Preserve their bytes, the published engine bytes and the ability to recover older states. The user has now changed the previous extension decision. Historical version tags and the separate contributor submission retain their original filenames.

| Question | Evidence needed | Action on a discrepancy |
|---|---|---|
| Can a reader recognize Emperor and find a useful entry point? | Review the small and wide layout, identity, accessible description and one complete command sequence from a fresh tree. | Repair confusing, inaccessible or untested steps. Keep human usability an open question. |
| Can a program change name without changing its behavior? | Pair every old image with a single new path, check bytes, rebuild and run the selected probes. Test missing, duplicate and corrupt entries. | Withhold the migration if any existing payload silently changes. |
| Is the identity independent of the decoder? | A bad image with the preferred extension must fail. An unchanged image read as bytes must preserve its interpretation. | Repair loader assumptions. Never approve a binary by suffix. |
| Do tools and links refer to the right version? | Inspect live paths, external references, ABI names, pinned receipts and benchmark entry points. Check assembly and guest paths from a clean checkout. | Resolve broken links and stale builds. Identify remaining consumer migrations. |
| What is actually usable? | Separate a host development tool, the executable engine, a PCP-OS runner, a firmware experiment, and evidence about each. | Remove unverified readiness claims. Treat a speed loss independently of correctness. |

The owner subsequently renamed the repository to [KirtusJ/emperor-lang](https://github.com/KirtusJ/emperor-lang). The former name and new address resolved to the same repository ID, 1502991482. Main at 8fb9a59, tags b0–b3 and the head of [PR 2](https://github.com/KirtusJ/emperor-lang/pull/2) at 03b8e3f matched the preceding local records. No contributor branches were edited. Product safety and suitability for any particular deployment remain outside this decision.

## G5 · Evidence and challenge

The strongest alternative is that the rename worked only in a directory carrying old artifacts. A separate Git clone of 787a245 was built without copying its output directory. Thirty commands completed there, including the documented example, 332 isolated process invocations, all five guest-record checks against rebuilt payloads, the full cursor survey, the two direct program suites, timing reanalysis and Lean runs for Direct, Bounds, Euclid, Control and Predicates. Fresh boots for all four applications were performed in the development tree with the same rebuilt bytes. The clean clone itself used record replay. The [host and guest evidence](B4.md) remains conditional on the test environment.

- [Migration check](../tests/migration.py) with history compared thirteen source blobs against db59f0c directly. The four manifest alterations tested were an omission, a substituted path, an invalid digest and a repeated key. They were all detected. The command ran an unchanged image explicitly named with a different suffix, refused its missing original path and rejected incorrect magic under the new suffix. Neon suggested the missing-file test.
- The current executables expose the new entry and a compatibility alias. The three rebuilt flat binaries retain the recorded lengths and digests. The guest runner's report label was deliberately changed, so its ELF and transcripts have their own identities.
- The vector wordmark was inspected in light and dark layouts. The mark and lettering are original paths, with an accessible name, no external assets or scripts. A local scan of 137 relative link occurrences in the checked tree resolved their targets. The operator verified the worked image's hex against its bytes. These checks do not establish usability for every viewer or rendering environment.
- The first local clone attempt stopped on a filesystem ownership check. Per-command exceptions for the two known repository paths permitted the clone without changing global Git settings. The first command log naming scheme also let the Lean Direct report replace the Python direct report on case-insensitive storage. The scalar campaign was rerun under a distinct filename. Its transcript, the application transcript and the runner record all matched the frozen data. The original missing log supplies no extra evidence.

## G6 · Disposition

Retain the .emp naming and the new command for experimental use. Historical tags b0–b3 have their original source conventions. Migration of outside consumers, accessibility with assistive technologies, platform-specific packaging and toolchain variation remain open. The checks address the named requirements and examples. No comparison establishing the efficacy of ACR QA itself was conducted.
