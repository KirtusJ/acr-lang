# Profile 1 programs

[Machine contract](../spec/1.md) · [Image generators](../tests/app_images.py) · [Semantic oracles](../tests/apps.py)

| File | Input | Output | W |
|---|---|---|---:|
| [gcd64.acr](gcd64.acr) | Two consecutive little-endian unsigned 64-bit words | Greatest common divisor as an integer, including gcd(0,0) = 0 | 680 |
| [sort16.acr](sort16.acr) | 16 arbitrary bytes | 16 sorted bytes, integer zero | 2385 |
| [ordered.acr](ordered.acr) | One mode byte, six required slots and six passed slots | Whether the slot convention holds | 161 |
| [pair4.acr](pair4.acr) | Four label pairs followed by a request pair | Whole-pair comparison with explicit unknown and malformed cases | 128 |

W is the structural upper bound on charged cells for a validated image. It excludes validation and has no time unit.

## Arithmetic and memory

**gcd64** performs up to 96 Euclidean reductions and checks that the remainder variable has reached zero. For positive decreasing pairs, reversing each proper division step requires at least the sum of the two smaller entries. With F₀ = 0 and F₁ = 1, the initial [Lean bound](../proof/Euclid.lean) excludes 96 reductions using F₉₆ = 51680708854858323072. A sharper argument uses the strict decrease and positivity of the last counted pair after the possible swap. It excludes 93 reductions using F₉₄ = 19740274219868223167. Inputs (F₉₂,F₉₃) need 92 reductions, including the initial swap and the step producing zero. The early zero case skips the reduction inside the loop. The charge is 296 + 4 times the number of reductions.

**sort16** uses private scratch, shrinking adjacent-exchange passes and two staged word stores. Each pass leaves the maximum of its active interval at the end. Exactly one inversion is removed per swap. The 120 comparisons therefore cost 975 + 3 times the initial inversion count including setup and return. Actual totals are 975 through 1335. Even for a reversed array the structural bound is loose because a repeat's static limit ignores how the inner count changes.

## Two Core applications

[ACR Core §§3.3 and 6.1](https://github.com/KirtusJ/acr-protocol/blob/532032da7f9b6182f3da14076672cb0a590ec90f/method/MODULES/01_Core/SOURCE/Specification.md) and [Record Contracts §4](https://github.com/KirtusJ/acr-protocol/blob/532032da7f9b6182f3da14076672cb0a590ec90f/method/SUPPLEMENTS/Core_Conditional/Record_Contracts.md) motivate both examples. The following encodings and local policies are stipulations of these examples.

**ordered** uses mode 1 for FULL and 0 for reduced. Zero pads unused slots on the right. Required gates are distinct numbers from 1 through 6 in increasing order with 1, 5 and 6 mandatory. FULL includes all six. Numerical order in reduced mode is a deliberate local restriction. Passed gates must be exactly an initial segment, possibly empty. All other data, including unknown modes, return zero. A repeated, skipped or transposed gate cannot hide behind its bit mask. The program cannot inspect omitted evidence, amendments or events outside the snapshot.

**pair4** treats 1 through 254 as opaque labels, 255 as unknown and (0,0) as an empty grant slot. A zero in the request or a half-empty grant traps 37, including after an earlier exact match. A request containing unknown returns 2. For determinate requests, one matching whole pair returns 1. Otherwise a slot compatible with the request after replacing unknown fields returns 2. All other inputs return 0. A request (2,10) does not match grants (1,10) and (2,11). Even a return of 1 says nothing about the issuer's standing, consent, freshness, required authority families or the permissibility of any action.

Fable proposed the pair encoding, ten tests and a finite alphabet census. Codex added the half-empty rejection and wrote the program. The OpenAI reading challenged the move from pair matching to permission. Neon's earlier prefix challenge motivated retaining raw order and multiplicity.
