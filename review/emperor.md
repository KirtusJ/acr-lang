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
