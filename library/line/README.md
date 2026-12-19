# Keyboard line editor

[This Profile 1 program](line.emp) implements an editing transition. Input and output are 40 bytes. The first four bytes hold event, argument, length and cursor in that order. Four reserved bytes precede 32 ASCII slots. The cursor is a gap index from zero through length. Live characters must lie in 32…126. The program clears unused output bytes, including event and argument.

| Event | Meaning |
| ---: | --- |
| 0 | Validate and copy |
| 1 | Insert the argument at the cursor |
| 2, 3 | Left, right |
| 4, 5 | Home, end |
| 6, 7 | Backspace, delete |
| 8 | Clear |
| 9–15 | Return event to the application unchanged as the scalar result |

A full insertion returns 16 with an unchanged line. Ordinary edits return zero. Movement and deletion stop at the edges. Invalid states or characters trap before publication. Applications choose the meaning of events 9–15. This editor handles neither Unicode nor operating-system key codes.

[Replay](check.py) checks insertion, deletion, malformed packets, full buffers and event sequences. [Results](checks.json) include native cases, a differential subset and a smaller PCP-OS run. After building the engine, run from the repository root with the research work directory available.

```sh
python -O library/line/check.py --rust --work PATH_TO_WORK
```
