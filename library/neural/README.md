# Fixed-point neural layers

Two independent Profile 1 images compute eight rows per call. Both take exactly 160 bytes. Bytes 0–15 are the unsigned input vector, with each value in 0…64. A larger value rejects the call. Bytes 32–159 contain eight contiguous rows of sixteen signed coefficients stored with offset 128. All multi-byte fields are little-endian.

For row i, let p be the dot product using the decoded signed coefficients. Division below rounds toward negative infinity.

| Program | Bytes 16–31 | Output per row | Successful steps |
| --- | --- | --- | ---: |
| [state.emp](state.emp) | Eight previous-token offsets followed by eight topic offsets, each stored with offset 128 | One byte, clamp(floor(p / 64) + token + topic, 0, 64) | 1,210 |
| [weight.emp](weight.emp) | Eight signed 16-bit biases stored with offset 32,768 | One unsigned 64-bit weight as defined below | 1,298 |

For the readout, set z = clamp(2048 + floor((p + 64 bias) / 16), 0, 4095). The weight is (256 + z mod 256) × 2^floor(z / 256). This is an integer piecewise-linear approximation to an exponential. Consumers normalize the weights. Each output is positive and below 2^24.

The implementation offsets signed products in the unsigned engine. A row has |p| ≤ 131,072. The readout adds its signed bias before clipping. The [oracle](check.py) uses signed Python integers directly. When chaining the two halves of a recurrent layer, keep the entire old input immutable until both calls have returned.

Run from the repository root after building the engine. The optional guest path expects the PCP-OS research work directory. The [record](checks.json) covers native, reference and guest cases. It establishes finite conformance, with no claim about neural quality.

```sh
python -O library/neural/check.py --rust --work PATH_TO_WORK
```
