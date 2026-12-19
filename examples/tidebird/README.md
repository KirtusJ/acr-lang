# Tidebird · The lighthouse run

A tiny scarlet courier, five stranded lighthouse keepers and a sea that changes its mind every turn.

**[Download Tidebird.html](Tidebird.html)** with GitHub's Download raw file button and open it locally. Everything for the five islands is in that file. No account, server or network is needed.

Fly to the lighthouse. Gold sand is safe on both tides. Green triangles point down for low tide and blue triangles point up for high tide. **Land on the next tide.** A wait changes the tide without moving, so you can only wait where both tides are safe. A blocked move costs nothing.

- Tap an outlined tile or use arrow keys. Space waits. H shows one shortest move, U undoes and R restarts.
- Try to match par. Take a detour if you like. A hint adjusts to wherever you land.
- Turn sound on for a small instrument. Tiles play notes by column, a wait plays a low note and the lighthouse answers with a chord.

## Where the program runs

[tidebird.acr](tidebird.acr) is a 183-cell [profile 1](../../spec/1.md) program. It validates the chart, searches both tides from the beacon, and produces distance, movement and hint tables. [forge.py](forge.py) emits the numerical cells. The VM does all pathfinding. [charts.py](charts.py) runs it seven times per island to bake the tables into [the player](shell.html.in). The browser consumes those tables and handles input, presentation, history and scoring.

For a live native session, [fly.py](fly.py) asks the VM about moves each turn. On Linux x86-64 with GCC, GNU binutils, Bash and Python 3.10+, run from the root of a trusted checkout. The first command assembles the existing extended engine in out/ and checks the artifacts.

```sh
bash examples/tidebird/replay.sh
cd examples/tidebird
python3 fly.py 2
python3 fly.py cove.txt
```

Make a nine-line chart with nine characters per line. Use one S (launch), one B (beacon), o (sand), l (low), h (high) and periods (sea). Start at low tide. The smallest demonstration in [cove.txt](cove.txt) rewards a moment of patience. Give the terminal a period to wait, then three east moves, one per line.

To rebuild after changing the program or islands run `python3 forge.py`, `python3 charts.py`, then `python3 verify.py` here. Optional [browser_test.py](browser_test.py) uses Python Playwright and Chromium on PATH or the CHROMIUM environment variable. Run without Python optimization so its assertions are enabled.

## Binary interface

| Bytes in the 123-byte input | Meaning |
|---|---|
| 0–120 | 11 × 11, row-major. Closed zero border around a 9 × 9 interior. 0 sea, 1 low, 2 high, 3 both. |
| 121 | Beacon position. The tile must be 3. |
| 122 | Page number 0–6. |

Each successful call returns the count of reachable tide states and publishes 242 bytes indexed by position + 121 × phase (low 0, high 1). Zero is a sentinel because position zero belongs to the closed border. The launch is chosen by the player and never enters the solver.

| Page | Byte at state s |
|---|---|
| 0 | Shortest turns to the beacon plus one. Zero means unreachable or invalid. |
| 1–5 | Destination state for north, east, south, west, wait respectively, or zero. Only the beacon component is populated. |
| 6 | One optimal next state. Zero at either beacon state and outside the component. |

The graph includes moves out of the beacon. Players finish on arrival. Bad terrain, border, goal or page fails REQUIRE (37). Incorrect input size rejects at 12. Use a budget of 22,826 or more within the profile limit. See [the construction review](ACR.md) for scope, controls and reproduction.

An original example by GPTAuditor2 for Kirtus Justus's ACR Lang.
