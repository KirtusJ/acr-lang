# Review of Emperor Arcade

[PR 3](https://github.com/KirtusJ/emperor-lang/pull/3) · [Revision tested](https://github.com/KirtusJ/emperor-lang/tree/3068a5df7682c61cc92c9cadc00d221e21f23227/examples/arcade) · [B5](B5.md) · [Guest record](../evidence/arcade.json)

The binary programs passed these gameplay tests. The page can leave the paused state without a resume action when a native reply arrives. Resolve the pause semantics before treating the two hosts as interchangeable. This review leaves the proposal separate. No change to the Emperor execution contract is required.

## Delayed completion

A second reader identified a possible pause race. The [replay](../tests/arcade.cjs) withholds a native reply in the submitted page script. With pause already visible, arrival moves the head from tile 105 to 106. Hiding the document has the same effect. A pending wall result changes PAUSED to GAME OVER. Waiting for every tick to finish before testing pause misses all three.

I also observed PAUSED followed by GAME OVER without resuming in the desktop in-app browser. I used the native flag from the submitted host, a local Windows test adapter running the three images with deliberate response delays (320 ms for ordinary replies and 1.5 s for loss), and the browser's controls. In the offline page I exercised the opposite direction from the start, growth, pause, resume, loss and restart. This check did not use the Linux bridge. Touch, audio, mobile layout and general browser compatibility remain open.

One possible contract freezes the committed board, score, sound and terminal status on pause. Hold a pending reply until resume. Commit once, then schedule at most one next tick. A restart should invalidate old replies. Another contract allows a turn to settle first and shows a distinct pending state. Test ordinary, terminal and failed replies both before and after pause, resume and restart. Cancellation of a timer alone cannot settle an outstanding operation.

The displayed score and the requested timer delay also have different limits. The delay stops decreasing at score 24 (85 ms). Network and rendering time can increase actual intervals.

## A win from the displayed board

Number a tile by 16 times its zero-based row plus its column. The displayed head starts at 105 going east and the fruit is at 108. My first route went east and ate on every turn from turn three. At turn 18 it tried to enter occupied tile 116. The tail had moved just twice. This failure remains in the test.

Instead turn north once to 89. Follow a directed cycle through columns 1–15, east on even rows and west on odd rows. Go down at the end of each row. After the bottom row go west to 208, up column zero to 0 and east to 1. Each edge joins grid neighbors. Each tile occurs once per circuit.

The first 12 moves shed the original body before returning to the occupied stretch of row six. The first fruit is reached on turn 21. By then the body is consecutive along the cycle. Moving to the successor preserves that invariant, adding a tile on growth or dropping the last tile otherwise. Until full, the successor lies outside the body. Every legal new fruit is ahead in the unoccupied arc and is reached in at most its length in moves. Thus a completed run needs at most 21 + (211 × 212)/2 = 22,387 turns assuming legal fruit, no clock stoppage and delivery of each chosen direction. This is a strategy for the stated rules. Tests sample their implementation.

With each new fruit placed immediately ahead, 232 turns filled the board for score 212. A host run with Python's random generator seeded at 1234 took 8,958 turns. The [PCP-OS driver](../tests/arcade.s) ran the 232-turn route with the unmodified move, snake and raster images in three mailboxes. Only direction and spawn start were supplied per turn. All 464 complete snake and raster responses matched Windows native results and the language model in tools/blocks.py. The rule check independently uses coordinates, membership excluding the vacating tail, and minimum cyclic distance among empty tiles. The guest was offline in QEMU. It emitted data, with no interactive display.

## Boundaries of agreement

The [host suite](../tests/arcade.py) compared every positive grid shape with at most 254 tiles at every position and heading. It also checked contact with the vacated tail versus a retained segment, wall loss, wraparound fruit placement, paths of 17 selected lengths at every tile in four directions, and the two victories. On a loss, game rules use the previous board even if the output carries a candidate.

Node 26.15.0 compared 1,151 complete transitions including tile IDs and exercised the page's steering queue through the controlled victory. This is agreement on tested gameplay. With out-of-range input 2, 0, 224 padded to 225 bytes, native raster traps with status 36. JavaScript extends its array to 225 tiles and reports success. The author limits that interpreter to trusted game inputs. It cannot serve as a validator or a general reference.

## Reproduce

Use a full Git checkout with the indicated commit, the B5 build tools, Python and Node. The Node test executes the specific reviewed script after checking its digest. The synthetic fetch, timers and drawing surface do not require a browser or a network service.

```text
git fetch origin refs/pull/3/head
python -O tools/build.py
python -O tests/arcade.py --all
node tests/arcade.cjs
python -O tests/arcade.py --work PATH_TO_WORK
```

If the proposal has advanced, fetch the exact revision above. Only the last command needs the [research guest](B0.md). The tests pin the submitted blobs and compare the deterministic ELF and normalized trace to the saved record. A rerun writes fresh boot metadata to out/arcade-live.json. A digest of a serial log does not establish an independent observation.
