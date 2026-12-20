# Emperor Core host bindings

This guide covers existing adapters for `.emp` and `.emps`. For new native routines, use the [x86-64 calling convention](../native/x64/README.md#call-it-from-an-existing-language) from the language that handles your scripting.

**An Emperor script runs the same `.emp` bytes that Core accepts directly.** A script unit is an Emperor program bound to a role, such as updating a batch of records or handling a desktop event. The host supplies the input and step budget and calls Core with the original image. Scripting requires no translation, second interpreter or additional instruction set.

[Folio Press](../apps/folio/press/README.md) uses this pattern to write a multi-page PDF. A bundle with the extension `.emps` concatenates complete images. [The runner](../cmd/empstream.md) supplies input windows and execution limits. The images choose the next image and the bytes to write. No source language is interpreted between these steps.

| Layer | Responsibility | Example |
| --- | --- | --- |
| [Emperor Core](../spec/README.md) | Defines the image format, instruction behavior, validation, step charges and result of one invocation. | A profile 1 image compares two token IDs and returns an integer. |
| Host binding | Defines the inputs, meaning of the reply, state carried between calls, allowed next steps and limits for the job. | [`empfold`](../cmd/empfold.md) calls an update image for each batch of records and a final image once at the end. |
| External automation | Chooses application work in another language. It can prepare inputs, select programs and verify their results. | [Python](../ai/puffin/compare.py) runs two Puffin checkpoints, starts a fold and checks the ranking against a numerical sort. |

The binding specifies how calls fit together. It can give a returned integer a role, such as selecting the next image from a fixed list. Only the host can open a file, start the next call or perform an external operation. If a Python or PowerShell loop chooses which application task to run next, that choice belongs to the external automation.

## Pass the image straight to Core

The [standard runner](../cmd/windows.s) and [file drivers](../cmd/empflow.s) embed the same engine. The [driver's call routine](../cmd/flow.inc) sets the budget and calls that engine in process. In the example below, PowerShell starts one fold process. Its 53 engine calls require no shell or JSON exchange between calls.

An embedded host can use [`emp_run`](../spec/abi.md) directly. Give the call exclusive use of a 16 KiB mailbox aligned to 16 bytes. Place the image at byte 1,024 and the input at byte 512. At byte 496 write four little-endian u32 words for image length, input length, budget and zero. Follow the ABI for the native call, then inspect the 288-byte result at offset zero. The [Rust binding](../rust/README.md) accepts the image as a byte slice. Core validates the full image on every invocation. Validation, data movement and services still cost time.

## Run the same image two ways

For the prompt **The penguin and the puffin**, two Puffin checkpoints favored different next tokens. [`disagree.emp`](../ai/puffin/disagree.emp) takes a 40-byte ranking summary and reports whether the two winning token IDs differ.

Use PowerShell 7.2 or later on Windows x64. [Build the commands](../docs/quickstart.md#build-the-runner) in a trusted checkout and run the following blocks from the repository root in the same shell. The captured scores are included, so this example runs offline without Puffin or Python.

### 1. Supply the summary directly

```powershell
$finish = '.\ai\puffin\disagree.emp'
$state = 'e103000022ae9cc0830200001bf79ac067030000be40a7c08302000039b691c00000000000050000'
.\out\emperor.exe $finish $state 14
```

```json
{"status":0,"offset":4294967295,"steps":14,"size":0,"value":"1","bound":14,"output":""}
```

The [state layout](../ai/puffin/README.md#binary-contract) places the two winning keys at byte offsets 0 and 16. The low 32 bits of each key encode `1279 - token ID`. The first four bytes, `e1 03 00 00`, represent 993 in little-endian order, giving ID 286. The second winner gives ID 408. The image checks the final count word and compares the encoded IDs. It returns `"1"` in 14 steps, with no payload.

### 2. Build the summary from every score

Bind the same image to the final stage of [`empfold`](../cmd/empfold.md). The caller supplies [`rank.emp`](../ai/puffin/rank.emp) as the update program, a [file of paired scores](../ai/puffin/puffin.bin), the record width in bytes and the budget for the whole job.

```powershell
$line = .\out\empfold.exe ai\puffin\rank.emp $finish ai\puffin\puffin.bin 8 63154
if ($LASTEXITCODE -ne 0) { throw 'Fold failed' }
$job = $line | ConvertFrom-Json -ErrorAction Stop
if ($job.phase -ne 6 -or $job.status -ne 0 -or $job.offset -ne 0 -or
    $job.calls -ne 53 -or $job.limit -ne 53 -or $job.accepted -ne 10240 -or
    $job.steps -cne '63154' -or $job.left -cne '0' -or
    $job.output -cne $state -or $job.value -cne '1') {
    throw 'Unexpected ranking, result or cost'
}
$job.value
```

The driver starts with 40 zero bytes. Each update receives that state, an eight-byte batch count and up to 26 pairs of scores in a 256-byte input. The image keeps the top two candidates for each checkpoint. The driver checks the size and cumulative record count before carrying the new state into another call.

Two probes, 50 updates and one final call account for all 53 invocations. The driver passes the last state to `$finish` and publishes both the state and the scalar. That explains why the job has an `output` field containing 40 bytes even though the final image itself produces zero payload bytes.

### 3. Test the boundary

```powershell
.\out\emperor.exe $finish (('00' * 36) + '00050000') 14
.\out\empfold.exe ai\puffin\rank.emp $finish ai\puffin\puffin.bin 8 63153
```

The first command supplies four invented zero keys and the required count of 1,280. The direct call succeeds and returns `"0"` because the two ID fields match. The finalizer cannot establish where its input came from. The caller must bind the expected programs to the intended data.

The second command intentionally exits with code 1. All 10,240 input bytes have been accepted, but the last return needs one more step. Phase 4 and status 32 leave both result strings empty. The [driver](../cmd/fold.inc) withholds the intermediate state on failure.

## Choose a host contract

| Task | Binding and division of work |
| --- | --- |
| Reduce fixed-width records | [`empfold`](../cmd/empfold.md) owns batching, count checks and finalization. The images define the state and compute the answer. |
| Parse a byte stream | [`empflow`](../cmd/empflow.md) runs a pair of images for each chunk and once more at end of file. Both replies must pass before either state advances. The [decimal example](../examples/flow/README.md) carries partial numbers across chunk boundaries. |
| Produce another program | The [packer](../library/packer/README.md) converts a 256-byte binary recipe into a candidate image. [`empdev`](../cmd/empdev.md) can validate and export the exact image prefix to a new file. Running the product takes a separate invocation and budget. |
| Handle a desktop event | The [desktop host](../desktop/README.md) starts at a declared entry. An image returns a continuation index and staged service requests. The host checks the index, dispatches supported operations and enforces limits. Index zero ends the sequence. |

The file drivers fix the call order. The desktop binding lets an image choose a continuation from a catalog. In both cases the application must identify which decisions live in the images and which depend on host code. For example, the [AI proposal adapter](../ai/README.md) uses PowerShell to enforce the caller's task and check the answer. The packer and the generated arithmetic program execute in Emperor. Puffin instead supplies scores to fixed programs.

For a new binding, record the host contract and version, exact image identities and profiles, input and output layouts, initial state, permitted transitions and effects. Set a limit on calls and a shared step budget. Define what happens on failure and when results become visible. [Composition](../spec/composition.md) covers accounting across calls. File access, elapsed time, host memory and recovery from external effects need separate controls.

## Why the scripting contract shares the Core language

Desktop work requires a way to name services, grant access and carry state. A new syntax would help authors express dependent calls. For example, reading a PDF and asking for its page count looks like one expression. The handle returned by a read becomes available only after a turn. Hiding that step can obscure where a failure leaves the document.

Emperor keeps one executable representation. A caller can take a finished image straight from storage into Core. The desktop host loads a binding table, checks the bundle and decodes device requests. There is no compilation step between levels. Core itself still interprets instruction cells, and dispatch has a [measurable cost](../tests/desktop/README.md#call-cost).

An offline notation or generator can help people author large applications without adding runtime translation. The resulting bytes remain authoritative. The [independent listing](audit.md) reconstructs the actual data flow, including old values read before a service replies. Reviewers can compare a changed image to the approved listing without trusting its generator.

This choice has a cost. The first document application needs over 200 small images. Reconsider a separate source language if controlled maintenance trials show fewer independently verified errors at comparable effort, especially for cancellation, history and asynchronous completion. Runtime text macros would need an explicit design of their own. The present host accepts binary programs.

[Documentation home](../docs/README.md) · [Write an image](../docs/authoring.md) · [AI examples](../docs/integration.md)
