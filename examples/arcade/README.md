# Emperor Arcade • Snake

Open EmperorSnake.html in a modern browser for offline play. Use the arrows, WASD, the pad or a swipe. Space starts, pauses and resumes. Eat apples and avoid the walls and your body. Speed rises every time you grow. A full board scores 212. Best scores use local browser storage when available.

## Native play

On Linux x86-64 with GNU binutils, GCC and Python 3.10+, change to `examples/arcade` and run `sh play.sh` from its directory. Open http://127.0.0.1:8765/ and look for NATIVE X86-64. Stop with Ctrl+C. On Windows, a Linux x86-64 WSL installation with these dependencies is a possible route, untested here. There is no Windows executable in this package.

The server runs only the bundled programs over loopback. Keep the server local. Each turn uses a new 16 KiB mailbox for each invocation. The browser holds state, handles the turn queue, prevents direct reversal, supplies a random start index, runs the clock and draws the returned tile IDs. The initial preview uses the embedded interpreter in both modes. On a failed native request play stops. There is no automatic interpreter fallback.

## Grid engine API

Use grid.py to emit the two reusable programs, then call native.run(image_bytes, input_bytes). The tuple fields are status, diagnostic offset, steps, scalar, structural bound and output byte list. Discard failed results.

- move.emp takes four bytes [width, height, index, direction]. Use positive dimensions with product at most 254. Row-major indices begin at zero. East, south, west, north are 0 through 3. The scalar gives the adjacent tile or 255 for a wall.
- raster.emp takes 225 bytes [count, tile0, ...] padded with zeros. It writes 224 one-byte tile IDs. Zero is empty. Sprite IDs begin at one. Overlapping sprites use the last submitted ID. Use boards of at most 224 tiles with both programs.
- snake.emp takes 228 bytes [candidate, length, fruit, spawnStart, head, ..., tail] padded with zeros. Use a unique body of 1–223 cells with fruit outside it. The caller supplies a legal movement candidate or 255. Events 0, 1, 2, 3 mean move, eat, loss, win. On loss ignore the payload and retain the old board. Otherwise read [newLength, newFruit, newHead, ...] from the 226-byte output. A win sets fruit to 255. Spawn scans forward cyclically for an empty cell, so placement is biased toward cells after occupied runs.

## Reproduction

Run `sh verify.sh` with Node.js 20+ also available, from `examples/arcade`. Keep Python assertions enabled. This rebuilds the shared library, programs and HTML, runs native checks and starts a temporary loopback host for replay. Node uses a simulated DOM with optional @napi-rs/canvas. To exercise a real browser separately, start play.sh and run `node smoke.cjs` with Playwright installed and CHROME set to a Chromium executable. That optional suite was not completed here.

Edit grid.py and snake.py to change the cells. Edit screen.html and vm.js for the host. Run verify.sh again to synchronize both modes. The JS interpreter supports only the trusted instructions and small values in these specific images. It lacks the native validator and full integer semantics.

Upstream assembly and specs in the repository root under engine/ and spec/ come from KirtusJ/emperor-lang at 177df6eebe941d3f23b73cbe8c725047e72df9d7. New wrapper, emitters, host, game and tests were built for this review. See Review.md and results.txt.
