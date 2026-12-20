# Emperor Arcade • Focused adversarial claim review

19 December 2026 · ACR Core 1.0 by Kirtus Justus · internal construction and assessment by the same assistant. No specialist modules or independent certification.

## G1 • Claim and acceptance

Can the upstream compact engine execute natively here and drive a reusable 2D tile engine followed by a playable Snake implementation? Require an actual x86-64 call with positive and negative controls, grid tests independent of Snake, state changes computed by Emperor cells, and an interactive host with replayable outcomes. A JS-only run, a hardcoded response or a visual mockup would fail the native criterion. Scope is a local prototype. Publication and upstream changes are outside this work.

## Construction and evidence

The upstream reference is https://github.com/KirtusJ/emperor-lang/tree/177df6eebe941d3f23b73cbe8c725047e72df9d7 . GNU as produced 2,325 bytes of text. GCC's ms_abi call adapts the Linux caller to emp_run. The raw .text SHA-256 was 68b252b064fce6749e4d3a0c369eec06bd70ad89772eb7329e907f6a269f1d90. This identifies this build. No byte-for-byte comparison with the Windows build was performed.

The first native call returned 42 in two steps. Budget one trapped at byte 24 with status 32. The harness checked preserved request bytes and cleared workspace. The generic movement and ID raster programs were exercised before constructing Snake. Their bounds are 55 and 902 cells. The Snake transition bound is 3,617. The sum of 4,574 covers fetched cells in three calls, excluding validation, transport, display and clock time.

## G5 • Attempts to disprove the claim

- Checked 2,000 moves over four grid shapes including 1×1. Checked 225 sprite counts with overlaps against a separately constructed list. Invalid directions, invalid tile writes and excessive counts trapped.
- Checked 5,005 transitions against Python expectations including synthetic disconnected bodies, moving into the vacated tail, self-hit, wall, near-full spawn and win. An additional 212-turn legal path filled all 224 tiles under controlled fruit placement. This used a different starting layout from the UI. It establishes reachability for that fixture.
- One step short after staging output, the native call published no payload. With zero budget the bound was available. A malformed final opcode was rejected before execution.
- Both host paths exercised growth, blocked reversal, pause, wall loss, restart and steering. Compared event, complete body, fruit and all sprite IDs for 672 turns across native HTTP and embedded JS. Agreement alone could hide shared errors, so the Python checks use separate rules. See results.txt and verify.sh.
- The Chromium wrapper lacked its executable. Node ran the actual page script with DOM stand-ins, deterministic clock calls and a canvas implementation. The initial field was inspected. CSS, physical gestures, audio, browser persistence and live timing remain unverified. The first replay harness lacked atob. Supplying Node's decoder fixed the harness before final replay.

## G6 • Disposition

SUPPORTED_IN_SCOPE for native execution, grid primitives and tested Snake gameplay transitions with host integration. UNRESOLVED for the full interactive experience on a real browser or device. The first opposing result on a valid input should reopen the corresponding finding. The engine is tile-based with a host renderer. Native desktop graphics, arbitrary external programs, uniform fruit sampling, safety assurance, Windows and PCP-OS game execution were not established. No external deployment or repository changes were made.
