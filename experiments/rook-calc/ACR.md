# RC-02 • Can a user define the calculation before entering any numbers?

**Supported for the supplied forms and sequence builder.** In the same guest, the inputs 2, 3, 4 yielded 20 on the add-then-multiply plan and 14 on the form that multiplies first. The user entered no arithmetic symbols. Complex multiplication and a quadratic with nonreal roots also ran on the recorded disk. This establishes the tested workflows. It does not establish general numerical accuracy or parity with every handheld function.

19 December 2026 · Fresh constructive FULL review using Kirtus Justus’s ACR Core 1.0 and Director Codex’s Astra Strategy 1.0.0. One assistant constructed and assessed the work. The supplied RC-01 audit is a source of challenges. Neither its authorship nor its broad soundness verdict is independently established.

## G1 • Claim, basis and external grounding

The task is to replace expression entry with scientific and complex-number workflows in Rook, cross-check the submitted review, demonstrate usage and provide a standalone proposal. The 160 entries count selectable forms, including related variants. They are not 160 independent algorithms. RC-01 disk SHA-256 was `dd622ea9f415c943509bf9ddf453e31682daa16d271b6eff38f28652e8c692e9`. The five engine sources were compared with [main at b541f61](https://github.com/KirtusJ/emperor-lang/tree/b541f61bbd8f3fac060495af1c6a166914a7ddfb/engine).

| External basis | Design consequence and limits |
|---|---|
| [Casio fx-991CW app selection](https://support.casio.com/global/en/calc/manual/fx-570CW_991CW_en/calculator_apps_and_menus/calculator_apps.html) | Use category-first numeric selection, statistics, equations, matrices, vectors and bases. Rook has fixed forms, without a spreadsheet or general expression editor. |
| [Casio complex calculations](https://support.casio.com/global/en/calc/manual/fx-570CW_991CW_en/using_calculator_apps/complex_number_calculations.html) | Accept rectangular components separately, support polar coordinates and make degree/radian selection visible. |
| [TI-36X Pro guidebook](https://education.ti.com/html/eguides/scientifics/PDFs/EN/TI-36X-PRO-Guidebook_EN.pdf) and [feature overview](https://education.ti.com/products/calculators/scientific-calculators/ti-36x-pro) | Include registers, scientific functions and calculus. The Rook calculus tools use polynomial formulas and a bounded cubic root finder. No arbitrary-function calculus or symbolic algebra. |
| [NIST DLMF §4.2](https://dlmf.nist.gov/4.2) | Define the negative real axis convention explicitly. For a zero imaginary part, the principal argument of a negative real is +pi. Signed zero does not select the lower side. Complex logs and powers use this argument in radians. |
| [NIST normal distribution](https://www.itl.nist.gov/div898/handbook/eda/section3/eda3661.htm) | Test a numerical cumulative integral separately from the density. Compare against Python NormalDist, without claiming tail-relative precision. |

These are external references for scope and conventions, not independent executions of this code.

## G2 • Strongest constructive case

In group 17 a complete step list is admitted before the first value. The ordered service list is displayed. Operands are collected separately. Each step consumes the preceding result and one new field. Errors keep the previously committed registers. The fixed forms specify other precedence and evaluation orders in advance. Arithmetic does not require a text expression.

| Component | Actual work | Static cell bound per invocation |
|---|---|---:|
| sequence.emp | Validates 1–8 IDs and stages the ordered service list | 416 |
| guide.emp | Checks category, tool and field counters, then returns the form ID and next field or completion | 36 |
| number.emp | Checks field syntax before accumulating digits, then returns magnitude with sign and scale | 913 |
| exact.emp | Executes checked integer and bitwise operations, Euclidean GCD and LCM, and stages 20 decimal digits | 1,544 |
| Native console and science.inc | Handle input, menu text, registers, output validation and x87 real, complex, matrix and other scientific arithmetic | Outside the Emperor cell budget |

The table matters when attributing results. Emperor executes the integer engine and the guided control programs. The freestanding C extension uses x87 for noninteger operations. This is a change from RC-01's general-register-only executive. Startup initializes x87, the build excludes SSE and MMX, IRQ0 uses no floating-point state, and CLI/STI still bracket the engine call. There is no process-level floating-point context switch. The original 148-cell scheduler-plus-job ceiling excludes all foreground work.

## G3 • Challenges

An attractive screen could hide a native-only mockup, malformed fields might reach arithmetic, and an invalid reply could interfere with the console. A single happy-path calculation would not expose these defects. The tests change a valid opcode, corrupt staged digits, compare every route with an expected vector and inspect actual key behavior. The numerical comparison and the pre-existing kernel controls answer distinct questions.

## G4 • Findings on the supplied RC-01 audit

| Challenge | Check and outcome |
|---|---|
| Deferred operator check | Replayed the 728-byte RC-01 fixture. An invalid space or dot followed by 21 nines trapped 33, while the short invalid forms trapped 37. The old issue was real. In RC-02 a field containing an illegal character fails syntax first. A single dot between digits is now a decimal point, so an oversized valid decimal still reports range. |
| Grammar and stale bytes | Checked all 256 middle bytes between fixed operands in the older fixture and inside the new numeric field. Repeated short fields with zero, FF and other nonzero tails. This does not exhaust every possible string. |
| Extended PS/2 events | The decoder consumes E0 pairs, accepts keypad Enter, ignores extended slash because no operator is needed, and skips the remaining E1 pause bytes. Arrow, Delete, right Control, Shift, digits and keypad Enter were sent through QMP. No stray question mark appeared. |
| FIFO draining | Empty and ignored events now differ. The loop continues over ignored events and remains bounded at 64 per turn. No maximum input throughput is asserted. |
| Untrusted reply bytes | Before commitment, all 20 exact-result digits must match a reconstruction from the scalar. A test changed the formatting offset to 8. The guest rejected the response and the old 42 still yielded 43 after adding one. Backspace cannot decrement position zero. |
| Overlength editing | A 33rd byte displays an excess marker. Backspace removes excess before editing the stored field. Both guest boards accepted the corrected 32-byte field. The previous 47-byte expression limit no longer applies. |
| Arithmetic attribution | A one-byte MUL-to-ADD change in exact.emp made inputs 6 and 7 return 13 instead of 42. This supports that path only. The scientific path has a different implementation. |
| Size and boot | An early split loader left a 512-byte gap and corrupted late catalog entries. The fixed DAPs read 64 sectors from LBA 1 and 63 from LBA 65. A reconstruction test checks both actual packets against the linked payload. Static state moved to 0x20000. The release has a 512-byte boot sector and 37,616-byte payload, padded to a 65,536-byte disk. |

## G5 • Judgment and limitations

- All 160 fixed routes matched one reference vector each in QEMU. An intermediate test mistook explanatory text for a result after a help-line change. The final check requires the expected output labels and exactly one occurrence per label.
- A separate guest run covered 500 seeded comparisons, 19 expected rejections and six additional boundary or convention checks. Among the successful probes the largest absolute discrepancy divided by max(1, absolute reference) was 8.143e-10. The threshold was 2e-8. The sample is concentrated on complex functions and a subset of scientific tools. It cannot bound all supported inputs.
- 5,640 exact host cases and 167 insufficient budgets passed. The prior 9,216 policy cases, 66,048 task cases, 780-dispatch wrap trial, masked IRQ trial, fault recovery and vetoes also passed. The PC used a raw 64 KiB disk. SeaBIOS on Q35 rejected that disk before guest entry, then booted a 1 MiB zero-padded copy. Both passing configurations exercised guided input and heartbeat progress.
- Counts are restricted to 100, factorial to 69, and sample size to 2–10. Some larger combinatorial values exceed the scientific output range. Normal CDF uses 1,024 Simpson panels to a truncated endpoint, with absolute standardized input at most 20. Trigonometric arguments are limited to one million radians and small divisors can be rejected near poles. Result magnitude must be zero or within approximately 1e-100 to 1e100. Cancellation, branch cuts and near-singular systems remain sensitive. No certified precision, real-time, isolation or physical-machine claims follow.

## G6 • Reproduction and review

Use [the boot and replay instructions](README.md), [captured serial output](evidence/demo.txt), [guest recording](Rook-Scientific.mp4), [report](evidence/report.txt) and [tool index](TOOLS.md). The movie uses 361 direct QMP VGA frames at 10 fps, with scripted input. Its playback rate is illustrative. The release disk hash is `e3d37b16699b025790e1e25015868915e6622031d9a8d174716cfc2215c729ba`. The experiment is self-contained when exported. It changes no runtime or prior PR. The Windows launcher was not tested. Reopen the relevant finding on a valid input that silently miscomputes, a workflow that asks for operands before the plan, a failed rollback, or a reproducible mismatch with the supplied disk.
