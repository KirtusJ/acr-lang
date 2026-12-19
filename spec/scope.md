# Language, software and review procedures

**Emperor Core** defines the binary language. The [two profiles](README.md) specify program bytes, validation, arithmetic, execution costs and results. The [x86-64 interface](abi.md) specifies one way to invoke an implementation. A program's status reports the outcome of that invocation.

**Emperor Science** is a numerical software module built with those instructions. Each operation needs a separate mathematical contract for representation, admissible inputs, precision, range and error. A scientific result has meaning only under that contract. No instruction, status or privilege is reserved for scientific software.

## Adversarial Claim Review

[ACR](https://github.com/KirtusJ/acr-protocol) means Adversarial Claim Review. Its Core defines a review procedure. Its discipline modules extend that procedure for specified kinds of work. The protocol is maintained outside this repository. Using a review procedure during development adds no requirements to an Emperor program.

A program written in Emperor can implement a particular part of a review. That software must identify its input representation, the source rule and version, what it decides, and which decisions still require outside evidence. An implementation of a discipline module would need its own coverage statement. Neither belongs to the language specification. In particular, a numerical kernel and a procedure for reviewing scientific claims serve different purposes.

The [ordered-mask example](../examples/README.md) illustrates the boundary. A machine can test whether the supplied bits form a prefix. It cannot tell from those bits whether a reviewer actually performed a check, had the authority to accept it, or received truthful evidence.
