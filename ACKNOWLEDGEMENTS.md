# Credits and scope

Emperor is a project by **Kirtus Justus**. The repository is available under the [MIT License](LICENSE).

## AI acknowledgements

For [Emperor x86-64](native/x64/README.md), OpenAI Codex implemented the assembler, byte checker, examples and verification programs. Claude Fable reviewed the assembly-language boundary, Gemini Neon reviewed register and flag handling, and an OpenAI API session proposed failure and overflow controls.

For the Folio desktop and Rook integration, Codex implemented and tested the changes. Claude Fable challenged navigation and admission conditions, Gemini Neon reviewed worker lifetime and an OpenAI API session proposed performance controls and clarified the scope of the documentation.

OpenAI Codex assisted with design, implementation, verification, experiments and documentation. Claude Fable contributed library routines, machine-level experiments and technical review. Gemini Neon contributed source interpretation experiments, tests and technical review. OpenAI API sessions contributed binary programs, an independent Rust implementation, proof work and adversarial tests.

For the [recipe packer](library/packer/README.md), Claude Fable produced the general builder and the associated model tests. The OpenAI API contributed the register reservation prefix and structural cost cases. Gemini Neon reviewed register conflicts and the request contract. Codex integrated the executables, checked the square-root target in Lean and tested the host and guest adapters.

For the [AI authoring examples](ai/README.md), Claude Fable supplied the distance cells and an OpenAI API session supplied the mean cells. Codex integrated the original responses, wrote the adapter and independent postconditions, and checked the arithmetic in Lean. Fable also reviewed the role of trusted caller inputs, suggested the separation between units and accumulation, and helped specify the artifact verifier. The test suite, rather than these attributions, defines the measured scope.

## Implementation and research records

| Work | Location and status |
|---|---|
| Experimental profile 0 code | [Five studies, full handoffs and count corrections](https://github.com/KirtusJ/emperor-lang/tree/2359ec86a29240c096f0bb37edf2b29789a24c78/audit/machine). Emulation and partial symbolic work, outside the shipped engine. |
| Library, packer and conservative temporary handling | [Original authoring trees](https://github.com/KirtusJ/emperor-lang/tree/0a87bad0fab3854a50bf963a01c4b435a2043bc3/audit/authorship), [shipped library](library/README.md) and [verification](library/packer/verification.md). [Wide arithmetic](https://github.com/KirtusJ/emperor-lang/tree/87c5806/audit/held/wide) remains experimental. |
| Performance | [Measurements and critique](https://github.com/KirtusJ/emperor-lang/tree/87c5806/audit), [dispatch](bench/dispatch.md) and [independent evaluator](reference/lib.rs). Emulated counts and timings answer different questions. |
| Application scripts | [Puffin scoring, window accounting and evidence](https://github.com/KirtusJ/Puffin/tree/c04b36c1aeee6a02090f5ab255c619e6fda15256/integrations/emperor). The application owns the scripts. The [fold driver](cmd/empfold.md) lives here. |
| Earlier context-mixing experiment | [Byte model and pretraining study](https://github.com/KirtusJ/emperor-lang/tree/3361e666acb88108bbcda4053fa000c9385bed2c/lm). A separate project from the pretrained Puffin transformer. |
| Rook Scientific | [Original application](https://github.com/KirtusJ/emperor-lang/pull/5) and [pinned arithmetic check](tests/calculator.ps1). |

Several experiments used separate sessions to limit shared context. The participants could still share training data, assumptions, test tools or hardware. Neither agreement between assistants nor an assistant's account of a run establishes correctness. The runnable checks, specifications and explicit assumptions are the evidence.

The [direct authorship experiment](bench/authorship/README.md) used one source across 16 submissions. The [study plan](https://github.com/KirtusJ/emperor-lang/tree/236c6d3/bench/authorship) and [experimental record](https://github.com/KirtusJ/emperor-lang/tree/8274521037bcf48364865471e07573e11fab0ecf/bench/authorship) preserve prompts, settings and request checks.

## Other projects

The [ACR protocol](https://github.com/KirtusJ/acr-protocol) is a separate work. Its authorship, versioning and terms are independent of Emperor. References to external software and research identify tools, sources and points of comparison. They do not imply endorsement.

For [Emperor scripting](scripting/README.md), Codex implemented the desktop host, application images and executable checks. Claude Fable, Gemini Neon and OpenAI API sessions evaluated separate-language proposals, host responsibilities, state ownership and reviewability. The [Folio](apps/folio/README.md) application uses the PDFium library and Windows services. Their licenses and runtime requirements are separate from Emperor's.
