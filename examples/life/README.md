# One generation of Life

[Image](life.emp) · [Generator, oracle and sweeps](../../tests/life.py) · [Machine contract](../../spec/1.md)

[life.emp](life.emp) advances Conway's Game of Life by one generation on a 16 by 16 torus. It is a profile 1 image of 54 cells and 448 bytes. The caller owns the board and decides whether to call again.

| Input | Output | Integer | W |
|---|---|---|---:|
| 32 bytes, one bit per cell | 32 bytes in the same layout | Population of the new board | 29451 |

Bit i of the board, counted from the least significant bit of byte 0, is the cell in column i mod 16 of row ⌊i / 16⌋. Each row is therefore a little-endian 16-bit word. Row 15 is adjacent to row 0 and column 15 to column 0.

## Run it

Build the engine once with `python -O tools/build.py`. The viewer then calls the compact engine once per generation and feeds each published board back as the next input.

```text
python -O tests/life.py --play glider --generations 4
```

```text
generation 4, population 5
................
................
................
................
................
................
................
........#.......
.........#......
.......###......
................
................
................
................
................
................
```

The other names are blinker, toad, block, rpentomino and spaceship.

## How the image works

The first loop unpacks the 256 input bits into one scratch byte each. The second loop visits every cell and adds the nine scratch bytes of the block centred on it. Offsets 15, 16 and 17 reduce modulo 16 to −1, 0 and +1, so no subtraction can trap at an edge. A sum of three gives a live cell. A sum of four keeps the centre as it was. Every other sum gives a dead cell. This is the usual rule restated with the centre included in the count.

Staged output cannot be read back. The image rebuilds each output byte in a register and stages it after every cell, so the eighth store to a byte replaces the seven partial ones.

The image contains no conditional block. Every successful call fetches exactly 29,451 cells, equal to W, whatever the board holds. A budget of 29,450 traps 32 at the return and publishes nothing, including the 32 bytes already staged.

## Verification and limits

```text
python -O tests/life.py
```

The check regenerates the image bytes and compares them with the file. It then compares all 288 reply bytes from two engine builds with an oracle that works on a Python integer. The inputs are the empty and full boards, every single cell, all 512 fillings of the block around each of the 256 cells, six named patterns at four placements and 20,000 seeded random boards at five densities. That is 151,354 boards. The slower Python model replays 30 of them. A glider must move one cell diagonally in four generations and return to its starting board after 64. Three fault controls per engine cover a short budget, a wrong input length and a preflight call. The run takes about 80 seconds here.

There are 2²⁵⁶ boards. The 512 fillings exercise the complete rule at every position on an otherwise empty board, and the random boards probe independence from distant cells without proving it. No Lean statement covers this image. The Rust evaluator was not run on it. The oracle and the image were written by the same author from the same reading of the rule. A successful return says only that one step was computed under the contract. It carries no claim about how many generations a caller ran or where a board came from.
