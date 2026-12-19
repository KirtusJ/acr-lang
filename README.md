# ACR Lang

ACR Lang is an experimental, general-purpose binary language for bounded computations. Programs are bytes. Names in the documentation describe operations for reviewers and tool authors. There is no source language to parse.

The intended starting point is an x86-64 implementation in assembly, a small independent definition of the machine and binary examples shared between a host and PCP-OS. An application of [ACR Core](https://github.com/KirtusJ/acr-protocol) will exercise the language without giving the application special instructions or authority.

**Research status.** This first commit records the proposed work before implementation. No program safety or fitness for deployment has been established. Do not use this project for safety-critical decisions.

- [Parent review, scope and acceptance criteria](review/parent.md)
- [Reference implementations and limits of comparison](review/precedents.md)

The repository contains original project work. Existing projects and protocol sources remain under their own terms.
