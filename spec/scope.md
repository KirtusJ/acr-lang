# Language, software and review procedures

**Emperor Core** defines the binary language. The [two profiles](README.md) specify program bytes, validation, arithmetic, execution costs and results. The [x86-64 interface](abi.md) specifies one way to invoke an implementation. A program's status reports the outcome of that invocation.

**Emperor Mathematics** is a numerical software module built with those instructions. Each operation needs a separate mathematical contract for representation, admissible inputs, precision, range and error. A scientific result has meaning only under that contract. No instruction, status or privilege is reserved for scientific software.

**Emperor Science** specifies physical quantities, units, domain assumptions and interpretation. It can invoke Mathematics. Neither Mathematics nor Core imports Science. A calculator can use either layer explicitly.

**Emperor Cryptography** provides a host-side verification interface over platform libraries. Artifact identity, authority to run and application correctness are separate decisions.

**AI integration** defines approval and postcondition checks for machine-produced proposals. A model provides untrusted data. The caller decides which task is allowed and which output satisfies it.

## Adversarial Claim Review

[ACR](https://github.com/KirtusJ/acr-protocol) means Adversarial Claim Review. Its Core defines a review procedure. Its discipline modules extend that procedure for specified kinds of work. The protocol is maintained outside this repository. Using a review procedure during development adds no requirements to an Emperor program.

| Subject | Authority and scope |
|---|---|
| ACR Core and the ACR modules | External specifications for carrying out reviews |
| Emperor Core | Language specification and execution contract |
| Emperor Mathematics | Numerical operations with explicit representation, cost, precision and error contracts |
| Emperor Cryptography | Host-side verification under a caller-provisioned artifact policy |
| Emperor Science | Quantities, units, physical assumptions and interpretation |
| An implementation of ACR Core in Emperor | Application software subject to a declared version and subset of the external rules |
| An implementation of an ACR module in Emperor | Separate application software requiring its own module version, scope and checks |

The repository supplies limited examples of rule checks. It contains no complete implementation of ACR Core or any ACR module. Passing a program test does not constitute a review decision. No ACR module is required to use Emperor Mathematics or Emperor Science.

A program written in Emperor can implement a particular part of a review. That software must identify its input representation, the source rule and version, what it decides, and which decisions still require outside evidence. An implementation of a discipline module would need its own coverage statement. Neither belongs to the language specification. In particular, a numerical kernel and a procedure for reviewing scientific claims serve different purposes.

The [ordered-mask example](../examples/README.md) illustrates the boundary. A machine can test whether the supplied bits form a prefix. It cannot tell from those bits whether a reviewer actually performed a check, had the authority to accept it, or received truthful evidence.
