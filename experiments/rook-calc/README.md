# Rook Scientific • RC-02

Choose the operation first. Rook shows the complete order of the inputs and prompts for one number at a time. The 16 calculator groups contain 160 fixed tools. Group 17 lets you build an ordered calculation before entering any values.

[Watch the 36-second guest recording](Rook-Scientific.mp4) · [Serial transcript](evidence/demo.txt) · [Tool index](TOOLS.md) · [Adversarial review](ACR.md) · [Replay report](evidence/report.txt)

## Try it

From this directory, start a disposable QEMU x86-64 PC with SeaBIOS. The supplied disk needs no installation. With Linux QEMU, use `sh run.sh` for the serial console. Set QEMU if your executable has a different path. On Windows with QEMU, try `Run-Rook.cmd` from the extracted directory. The Windows launcher is untested. For the VGA screen plus serial input use

```sh
qemu-system-x86_64 -machine pc,accel=tcg -cpu qemu64 -m 16M -smp 1 -nic none -monitor none -no-reboot -no-shutdown -serial stdio -drive file=Rook.img,format=raw,if=ide,snapshot=on
```

Press **C** at the task trace. Choose groups with two digits and tools with one more digit. Menu digits act immediately. Submit each numeric field with Enter.

| Goal | Choose | Enter in order | Result |
|---|---|---|---|
| Add first, then multiply | 17, then 13 and Enter | 2, 3, 4 | 20 |
| Multiply first, then add | 16, then 1 | 2, 3, 4 | 14 |
| Multiply two complex numbers | 06, then 2 | 3, 4, 1, −2 | 11 − 2i |
| Solve a quadratic | 08, then 1 | 1, 2, 5 | −1 + 2i and −1 − 2i |
| Find the sample standard deviation | 11, then 3 | 3 for count, then 1, 2, 3 | 1 |

In group 17 enter **one to eight step IDs** as one string. The digits 1 through 8 mean add, subtract, multiply, divide, power, nth root, percent and hypotenuse. Enter confirms the whole plan. The first number starts the accumulator. Each step uses the next number. For example, 13 means add the second number and then multiply that sum by the third. Percent computes the given percent of the accumulator. Errors leave the prior answer intact.

## Controls

- **Backspace** edits the current field. **B** at an empty operand revisits the previous field. **Esc** cancels back one menu level and eventually returns to the trace. On the result screen **R** repeats the form and **H** returns home.
- **A** recalls the first result and **I** the second, or zero on a single result. **P** supplies pi and **E** Euler's number. Use **M** for memory. Enter the single letter instead of a numeric field and press Enter. Binary and octal digit fields take raw digits only.
- **S** saves the first answer from home or the result screen. At home **L** loads memory and **Z** clears memory. **D** toggles degrees and radians. Complex analytic functions in group 07 always use radians. Registers are volatile.
- Enter optional minus, decimal digits and at most one point, without spaces or an exponent. No operation symbol is required. A field can hold 32 bytes. Its unsigned digits with the point removed must fit uint64. Excess input shows a red exclamation mark. Backspace can undo the excess or Enter rejects the field. Use interactive input rather than pasting long lines.
- In trace mode the inherited controls are P pause/resume, F one-shot producer starvation, R recovery and H halt. Close the VM separately. The calculator hides rows while background work continues unless paused.

### Numerical limits

Group 01 uses exact checked unsigned integers through 18446744073709551615. Its division rounds down. The decimal/scientific path uses x87 extended precision and displays up to 12 significant digits. Registers retain the working precision. Matrix entries are row-major. Sample counts range from 2 to 10. A pair is entered as x then y. Calculus is for the listed polynomials. Bisection needs a sign-changing interval or endpoint root. Base inputs represent 32-bit unsigned values. Shifts use 0 through 31. Counting limits and domain checks are listed in the menu or [review](ACR.md).

## Reproduce

Linux x86-64, GCC, GNU binutils, Python 3.10+, QEMU and SeaBIOS are required for the full suite. FFmpeg with libx264 is needed only to recreate the movie. No Python packages are required.

```sh
sha256sum -c SHA256SUMS
sh verify.sh
python3 package.py
```

The checkout uses the repository engine. The exported Rook-Scientific.zip includes the exact five engine sources and can be extracted separately. Package the unmodified checkout before rebuilding if your compiler differs. The manifest checks the recorded bytes. `sh build.sh` rebuilds the guest alone. `sh verify.sh` also builds the test controls, runs native and guest comparisons and writes replay/ without replacing evidence/. The complete catalog and numerical logs regenerate locally. `python3 demo.py` overwrites the recording with another capture. The supplied recording is direct QEMU VGA output scaled with nearest-neighbor sampling, with scripted COM1 input and no simulated overlays.

The 64 KiB image boots on pc. The tested Q35 firmware rejected this small disk. The Q35 tests pad a temporary copy to 1 MiB without changing the boot payload. No physical-device support is claimed.

The evidence text copies trim trailing spaces and show backspace as <BS>. Full local replay logs are generated separately.
