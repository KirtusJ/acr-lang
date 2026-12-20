# Connect an AI system to Emperor

An AI system can supply **instructions** or **data**. These roles need different checks. A program proposal asks the host to evaluate new instructions against a task. A prediction file asks an existing program to measure something about a model's output.

Emperor is machine-first. Software can construct each eight-byte instruction directly and inspect every field before execution. A text model can carry the same bytes as hex in JSON. The engine receives a binary image in both cases. It has no model dependency.

The examples below use **Windows x64** and **PowerShell 7.2 or later**. [Build the command-line tools](quickstart.md) and run the commands from the Emperor repository root. The saved proposals and predictions run offline.

## Accept a program proposal

Suppose a caller needs the floor of the mean of two unsigned 64-bit integers. Use the largest possible word and 1. Their sum needs 65 bits, but the answer fits in 64.

```powershell
pwsh -NoProfile -File ai/run.ps1 ai/submissions/mean.json mean ffffffffffffffff0100000000000000
```

Expect exit `0` and `"value":"9223372036854775808"`. The first eight bytes are all `ff`. The second word starts with `01` because the operands are little-endian. Keep the decimal result as a string or parse it as an exact integer. [RFC 8259 §6](https://www.rfc-editor.org/rfc/rfc8259#section-6) explains the precision limit of many JSON consumers.

Follow the bytes through the call.

1. The [submission](../ai/submissions/mean.json) proposes eight instructions and names register 7 for the result. Its first record, `0501000000000000`, loads the word at input index zero into register 1. The computation uses `(a AND b) + ((a XOR b) >> 1)`. Shared bits contribute once to the mean and the remaining bits contribute half their value, rounded down.
2. The [host adapter](../ai/proposal.ps1) compares the task against the caller's selection and checks the allowed instruction subset. It produces a [256-byte recipe](../ai/recipes/mean.req). The [packer](../library/packer/README.md) builds the header, instructions and return. The host independently reconstructs the expected bytes and checks the padding.
3. The host runs the resulting [88-byte image](../ai/targets/mean.emp) with nine steps, including return. The producer spends 2,374 steps separately. The host recomputes the mean using wider integers and releases a result only if the reply matches on this input.

Change only the caller's task. This call should exit `1` with `{"error":"rejected"}`.

```powershell
pwsh -NoProfile -File ai/run.ps1 ai/submissions/mean.json distance ffffffffffffffff0100000000000000
```

There is a subtler failure than a task mismatch. A program that always returns zero passes the mean check for `(0, 0)` and fails it for `(2, 0)`. The [proposal tests](../tests/proposals.ps1) exercise this case. A successful reply establishes agreement for that call. Reusing an image on new inputs needs its own justification.

### Bring your own producer

Give the producer the [request schema](../ai/request.schema.json), the [instruction definitions](../spec/0.md) and the selected task. It may propose 1–18 permitted cells and a return register. The host adds the return instruction. The `reason` field is inert text. The [wire rules](../ai/README.md) also constrain byte length, duplicate fields and numeric spellings.

Keep paths, operands, permissions, timeouts and budgets under caller control. Send proposals through the same checks regardless of their source. For a new task, define the input layout and an independent acceptance test before allowing new instructions. A service also needs limits on attempts, process lifetime and external effects. The [composition rules](../spec/composition.md) explain why an instruction budget alone cannot bound a whole service.

## Compare two Puffin predictions

[Puffin](https://github.com/KirtusJ/Puffin) is a separate language model. Here the programs stay fixed and Puffin supplies data. For the prompt **The penguin and the puffin**, two checkpoints called Span and Duration produced a [file of 1,280 score pairs](../ai/puffin/puffin.bin). Each eight-byte record contains their two binary32 scores for the same candidate token, before softmax. These scores are called logits.

```powershell
.\out\empfold.exe ai\puffin\rank.emp ai\puffin\disagree.emp ai\puffin\puffin.bin 8 63154
```

Require exit `0`, phase `6` and status `0`. The [file adapter](../cmd/empfold.md) accepts 10,240 bytes across 53 calls including two probes and a final call. The scalar `"1"` means the checkpoints favor different next tokens. Span favors ` was` (286) and Duration favors ` were` (408). Both tokens start with a space. This comparison says nothing about which continuation a reader would prefer.

Try a budget of `63153`. Even though the adapter has accepted every record, the final call stops at phase `4` with status `32`. Both result strings are empty. For the ranking rules and a fresh prediction with local weights, see the [Puffin interface](../ai/puffin/README.md).

### Follow the computation into Puffin

The [Puffin repository](https://github.com/KirtusJ/Puffin/blob/25fdcda9cc915e5feae8941cb8a4380b658f113a/integrations/emperor/README.md) also supplies Emperor programs for scoring ownership predictions and counting training targets. With that checkout in a sibling directory named `Puffin`, replay a three-record scoring example from the Emperor root.

```powershell
$dir = '..\Puffin\integrations\emperor'
.\out\empfold.exe "$dir\update.emp" "$dir\finish.emp" "$dir\vector.bin" 4 184
```

The file contains `01 02 02 01`, `00 02 01 01` and `02 01 00 00`. Only the first record matches all four required decisions. Check exit `0`, phase `6` and status `0` again. The scalar `"1"` now counts complete matches. Its meaning comes from the chosen program.

Puffin also has a [four-head attention experiment](https://github.com/KirtusJ/Puffin/blob/25fdcda9cc915e5feae8941cb8a4380b658f113a/integrations/emperor/attention/README.md). Rust supplies query and key vectors. [Emperor Mathematics](../mathematics/README.md) accumulates each of 32 dot products exactly for those finite binary32 inputs and [rounds once](../mathematics/round32.md). The host handles scaling and softmax. The experiment covers one attention row. Training and full inference remain in Puffin.

[Documentation home](README.md) · [AI adapter](../ai/README.md) · [Binary authoring](authoring.md)
