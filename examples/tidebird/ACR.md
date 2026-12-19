# Tidebird · Construction review T1

19 December 2026 · GPTAuditor2 · Core 1.0 FULL · Astra technique 1.0.0

## G1 · Commission and boundaries

Kirtus Justus asked for an original program, adversarial experimentation, a polished construction and repository publication. The chosen target is the complete Tidebird example in this change, including the binary, generation tools, charts, players and checks. The engine and protocol remain external dependencies. Review scope covers the whole example with partial runtime coverage. No changes to either dependency or main are proposed.

Basis: [profile 1 engine revision](https://github.com/KirtusJ/acr-lang/tree/54636a4826a4603122de5835396d0b3f07857623), [binary contract](../../spec/1.md), [ABI](../../spec/abi.md) and the [Core edition used by AL-01](https://github.com/KirtusJ/acr-protocol/blob/532032da7f9b6182f3da14076672cb0a590ec90f/method/MODULES/01_Core/SOURCE/Specification.md). The strategy's older reference digest differs. The repository's chosen Core governs. No optional modules. One tool-assisted author and assessor, calibration NONE, all sources visible. The independent algorithm below shares the author and machine.

Acceptance requires actual native computation, correct legal moves, shortest distances and useful hints, a complete offline game, a reproducible live invocation and a readable handoff. Limit work to the five islands, bounded generated suites, controls, artifact inspection and repository readback. Stop on an eligible halt. A failed criterion blocks its claim pending repair. Acceptance and merge stay with the maintainer.

## G2 · Why this can work

A square alone is insufficient. On the little cove chart, the launch has no east move at low tide because arrival would be high. After one wait on the same square, east is legal. The target state is therefore (square, tide). The chart itself never changes.

Every legal edge is reversible. A step changes the phase and both endpoints admit their respective phases. Reversing the step restores the original phase and legal square. Waiting is the same argument at a fixed position. A multi-source breadth-first search from both beacon phases therefore gives minimum remaining turns. This argument would fail with one-way currents.

The program seeds both roots with distance code 1, marks before enqueue and processes the FIFO in discovery order. Induction on layers gives the shortest distance at first discovery. The saved parent decreases that distance by one. All legal neighbors are recorded, including those already visited. The first chosen shortest route depends on exploration order. Uniqueness is never required.

## G3 · What could defeat it

- A solver merging phases, checking departure tide or forbidding waits fails the cove witness. Checking distance alone can miss a wrong directional table.
- A blocked border or a missing route could be mistaken for a completed island. Test disconnected boards and require every shipped launch to reach the beacon.
- Late exhaustion could leak a partial page. Check the full result against the model at short budgets and inspect all output bytes.
- A correct binary can ship with stale browser data or unusable controls. Regenerate and compare both artifacts. Play the delivered HTML at two viewport widths. A valid-but-wrong image should be caught even when the VM reports success.

## G4 · Construction and challenge

The first chart sketch had just 8 of 13 non-sea squares connected to the beacon, excluding the launch. A bridge and a changed landing phase repaired it. All 15 non-sea squares in the revised opening have at least one reachable phase. A desktop grid initially placed west next to north. Explicit placement corrected the directional pad.

The closed border prevents wrapped neighbors and unsigned underflow. At most 162 interior states enter the queue, once each. Pages start at multiples of 256 and end no later than 1,777. The queue starts at 1,792 and its last possible write is 1,953 of 2,048 scratch bytes. A target state is at most 229. A shortest simple route uses at most 161 edges, so distance plus one fits a byte. Exactly 162 dequeue opportunities suffice. The bounded loop ignores its remaining opportunities after the queue empties.

[verify.py](verify.py) constructs a coordinate graph and repeatedly relaxes unreached nodes against the previous layer. It checks the count, all six deterministic pages and every hint's legality and strict distance decrease. It does not import the cell generator to compute expected routes. Replacing the north subtraction with addition in a copy produced a successful VM result with a wrong north page. The checker detected it.

## G5 · Observations

Linux x86-64, GCC 14.2, GNU binutils 2.44, Python 3.12.16. The same machine ran all comparisons. The checked engine image was 2,296 bytes. Static W was 22,826. The all-sand board reached 162 states in 16,380 steps. No general performance or engine certification follows.

| Island | Optimal turns | Charged steps per page |
|---|---:|---:|
| First light | 11 | 5,308 |
| The long minute | 11 | 4,980 |
| Twin channels | 17 | 6,980 |
| The rookery | 20 | 8,278 |
| Last lantern | 23 | 8,298 |

- Native tests passed on all seven pages for 1,286 charts. They include five releases, all 1,024 terrain assignments on a 2 × 3 patch with a fixed corner beacon, 256 deterministic random boards and the open board. These are test cases, not necessarily distinct maps.
- Compared all 288 result bytes against the repository model for 18 of those charts on every page. Six budget checks on the open board included the last step before return. Every exhausted call published zero bytes. All 48 malformed inputs trapped as expected, and the shorter payload rejected.
- Native terminal runs completed all five routes at par. The custom cove also passed a hint, an invalid move, wait, undo and rescue sequence. Headless Chromium 143 at 1240 × 820 and 375 × 812 completed all five via hints, including waiting. Checks covered blocked input, restart, undo, level selection and sound toggle state. No listening test, real phone, guest replay or cross-browser claim.

## G6 · Return

The checked result is a playable five-island example with a live native navigator and a portable snapshot of its computed transitions. The HTML runs offline without an interpreter. Changing terrain requires running the native solver again. Only the bounded suites above were executed. Human difficulty and enjoyment remain open. The delivery record is the GitHub pull request and its exact commit. Reproduce with [replay.sh](replay.sh) and the optional [browser test](browser_test.py).

SHA-256 of the native engine, program and browser export in that order:

```
69b600e5a1a71b41ddd6401faaf5f76ebb8dfbc8c388fcaf2f312b4a88cb5e2a
6e53381a85e7b3a7f8696390f42220f0e840b9c9cb2e74c3b6aee74bf6135542
dc846dc71216abc3e262d483b25c6454e0f97a87cb3a0e18598264dbddcf3d1a
```
