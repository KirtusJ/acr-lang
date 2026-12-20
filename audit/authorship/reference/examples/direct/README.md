# Direct Emperor programs

Two OpenAI API routes supplied programs as complete hexadecimal byte streams. The extraction step only removed the transport formatting. The four payloads were preserved unchanged through [the migration](../../review/emperor.md). No compiler, generator, application helper or model inference runs inside these programs.

All words are unsigned and little-endian. A slot mask uses bit zero for slot zero. A one indicates availability. The caller supplies an immutable snapshot and decides what to do with any returned proposal. There is no implicit persistence, mutual exclusion or transfer of ownership.

| File | Input in order | Return and output |
|---|---|---|
| [reserve.emp](reserve.emp) · 72 bytes | One 64-bit free mask | Return the mask with its lowest one cleared. An empty mask stays empty. |
| [credit.emp](credit.emp) · 128 bytes | Three 64-bit words for remaining, increment and ceiling | Return the capped sum, even when the mathematical sum exceeds the word range. An initial balance above the ceiling traps. |
| [admit.emp](admit.emp) · 208 bytes | A 64-bit mask and one byte for quantity | Return 1 and stage the residual and allocated masks on success. Return 0 and stage the original mask and zero if unavailable. A quantity above 64 traps. |
| [charge.emp](charge.emp) · 232 bytes | Credit inputs followed by a 64-bit charge | Replenish as in credit, then accept the charge if affordable. Stage final balance and actual charge. Return 1 on acceptance and 0 on refusal. The replenishment survives refusal. |

Requesting zero units succeeds. A refusal is a successful machine result. A trap publishes no payload, even if the program had already staged a word. See [the review](../../review/B4.md) for the measured scope and one corrected count.

## Allocation example

```powershell
.\out\emperor.exe examples\direct\admit.emp 2a0000000000008003
```

The free bits are 1, 3, 5 and 63. Three are requested, so the low three are consumed. The result is 1, with output `00000000000000802a00000000000000`. Changing the last input byte to 05 asks for more than are available. The result becomes 0 and the staged mask pair is `2a000000000000800000000000000000`. The caller need not implement a partial-allocation rollback.
