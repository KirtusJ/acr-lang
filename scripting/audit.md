# Inspect desktop scripts from their binary images

The [desktop audit](../tools/desktop_audit.py) reads `application.json` and the catalogued `.emp` files as data. It reconstructs which frame words each image reads, which requests it stages and where execution can go next. It runs without the application generator, desktop runtime, PDF library or native engine.

Use Python 3.11 or later from the Emperor repository root. The default bundle is [Folio](../apps/folio/). Pass another trusted local bundle directory as the first argument to inspect it.

```powershell
python tools/desktop_audit.py --image next-set.emp
python tools/desktop_audit.py --image line-write.emp --json
python tools/desktop_audit.py --check tests/desktop/flow.json
python -O tests/desktop/audit.py
```

Omit `--image` to list the entire catalog. Repeat it to select several images. The tool checks all catalogued images before displaying a selection.

## Read a turn

```text
   9 next-set.emp
     reads F3    old F3
     [0] 769 1:copy((F3 + 1), 0, 0, 0, 0, 0, 0) -> F3
     next 0:stop
```

Image 9 reads the fourth eight-byte word of the input frame, at offset 24. Its first output request has tag 769. The low byte selects service 1, which returns its first argument. The remaining bits select destination F3. The seven arguments include zeros for unstaged words. Destination zero discards the service result. Continuation zero finishes the event after request processing.

The [host](../desktop/windows/Machine.cs) supplies one input snapshot per turn. All requests and the continuation use that snapshot. Even the last request cannot read a frame value delivered by the first request until another image runs. In the listing, `old` marks every slot both read and targeted in this turn. Incrementing F3 deliberately uses its prior value. A new handle needed by a subsequent request must cross a turn boundary. Compare `demo.emp` with `sheets.emp`.

The `review` field highlights overlaps where the destination does not receive a copy expression referring to itself. This heuristic leaves deliberate counter updates visible under `old`. Inspect all uses of the slot. A self-update can coexist with another unexpected read. Branches use `condition ? true : false` and show both possible continuation IDs and names. The symbols describe data dependencies. Conditional register selection can follow arithmetic that has already executed.

## Check changes

The catalog pins raw image bytes. [flow.json](../tests/desktop/flow.json) separately records the SHA-256 of each decoded row, encoded as compact JSON with sorted keys. This covers the image position and name, action entries and input slot bindings, frame reads, request order, tags, argument expressions, destinations, overlap flags and continuation tree. Exit 0 indicates a match, exit 1 names changed rows and exit 2 indicates a decoding, input or usage error.

The [tests](../tests/desktop/audit.py) change a frame offset, a history slot, an in-range branch target and a service argument. Each mutation updates the image digest. For the stale argument the test also rewrites the catalog digest in a temporary bundle. The listing still changes. A different register holding the same return constant can leave the listing unchanged, so keep both checks.

For an intentional change, compare the old and new listings before replacing any reference. With PowerShell 7, write candidate digests to a fresh file and inspect the differences.

```powershell
python tools/desktop_audit.py --pins > flow.next.json
if ($LASTEXITCODE -ne 0) { throw 'Could not decode the bundle' }
git diff --no-index -- tests/desktop/flow.json flow.next.json
```

Git returns 1 when files differ. After reviewing the affected images, copy the approved candidate to `tests/desktop/flow.json` and rerun the checks. Keep that reference separate from bundle generation.

## Scope

The decoder accepts the desktop ABI 1 subset of [profile 1](../spec/1.md) with fixed, aligned word accesses, arithmetic, comparisons, conditional selection and optional nested terminal IF/ELSE blocks choosing static targets. It rejects unsupported cells, repeated stores to one output word, duplicate frame destinations, identical slot-write addresses, unknown services and unknown continuations. It cannot infer every possible alias between computed addresses.

The listing shows possible requests and paths. It does not establish branch reachability, absence of traps, valid handles, correct host service behavior, permission to act or application correctness. It excludes literal table contents, UI policy and instructions with no listed effect. The tool checks the image digests inside the catalog. The desktop loader separately checks the catalog digest. Anyone able to replace the reference can change the comparison.
