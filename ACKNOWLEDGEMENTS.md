# Credits and scope

Emperor is a project by **Kirtus Justus**. The repository is available under the [MIT License](LICENSE).

## AI acknowledgements

OpenAI Codex assisted with design, implementation, verification, experiments and documentation. Claude Fable contributed library routines, machine-level experiments and technical review. Gemini Neon contributed source interpretation experiments, tests and technical review. OpenAI API sessions contributed binary programs, an independent Rust implementation, proof work and adversarial tests.

For the [recipe packer](library/packer/README.md), Claude Fable produced the general builder and the associated model tests. The OpenAI API contributed the register reservation prefix and structural cost cases. Gemini Neon reviewed register conflicts and the request contract. Codex integrated the executables, checked the square-root target in Lean and tested the host and guest adapters.

Several experiments used separate sessions to limit shared context. The participants could still share training data, assumptions, test tools or hardware. Neither agreement between assistants nor an assistant's account of a run establishes correctness. The runnable checks, specifications and explicit assumptions are the evidence.

The [direct authorship experiment](bench/authorship/README.md) used one source across 16 submissions. The [study plan](https://github.com/KirtusJ/emperor-lang/tree/236c6d3/bench/authorship) and [experimental record](https://github.com/KirtusJ/emperor-lang/tree/8274521037bcf48364865471e07573e11fab0ecf/bench/authorship) preserve prompts, settings and request checks.

## Other projects

The [ACR protocol](https://github.com/KirtusJ/acr-protocol) is a separate work. Its authorship, versioning and terms are independent of Emperor. References to external software and research identify tools, sources and points of comparison. They do not imply endorsement.
