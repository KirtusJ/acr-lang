# Landscape and pretraining

Where RoBird sits among published systems, and what pretraining does for it. Investigated 2026-12-19.
Figures in the first two sections are from the cited pages and papers as returned by web search, not
measured here. Some are self-reported by their authors.

## Published systems on enwik8 and enwik9

| system | kind | enwik8 | enwik9 | cost noted by the source |
|---|---|---|---|---|
| Nacrith (2026 preprint) | pretrained 135M transformer + n-gram, token mixing | 0.939 bits/byte, self-reported, weights not counted | | GPU |
| Transformer-XL with dynamic evaluation (2019) | transformer, many passes, test split only | about 0.94 | | GPU training |
| nncp (Bellard) | transformer trained online in one pass | 14,915,298 bytes (v3.2) | 106,632,363 bytes, 0.854 bits/byte | 2.8 days for enwik9, GPU |
| cmix v21 | hundreds of mixed models + LSTM | 14,623,723 bytes | 107,963,380 bytes | 16 to 64 GB RAM, 0.5 to 5 KB/s |
| fx2-cmix, Hutter Prize record (Sept 2024) | cmix tuned for enwik9 | | 110,793,128 bytes total | within the prize's CPU limits |
| ts_zip (Bellard) | pretrained RWKV 169M, weights not counted | | 135,443,237 bytes, 1.084 bits/byte | GPU, up to 1 MB/s |
| paq8px v206 -12L | context mixing, many specialised models | 15,849,084 bytes | | slow, CPU |
| LLMZip, FineZip | pretrained 7B to 8B LLM + arithmetic coding | 0.71 bits/char on 1 MB of text8 (LLMZip) | | 9.5 days per 10 MB (LLMZip), 4 hours (FineZip) |
| zpaq -m57, one block (measured on the `codex/robird` branch) | context mixing | 19,084,598 bytes | | |
| zpaq -m5, default blocks (measured here) | context mixing | 19,625,015 bytes | | 243 s |
| **RoBird, 1.28 billion words (measured here, twin)** | context mixing in Emperor | **19,359,208 bytes** | | twin 3 µs/byte, engine about 130 µs/byte |

Reading of the table:

1. **Two families lead.** Online-trained neural models and heavy context mixers (nncp, cmix) reach about
   1.17 to 1.19 bits per byte on enwik8 with no outside knowledge. Pretrained language models used as
   predictors (ts_zip, Nacrith, LLMZip) go lower on English text, but their weights are outside knowledge:
   the Large Text Compression Benchmark and the Hutter Prize count the decompressor, and a follow-up to
   "Language Modeling Is Compression" found that large models only win when their parameters are not counted.
2. **RoBird is in the light context-mixing class**, next to lpaq and zpaq, not the cmix class. The gap to
   cmix is about 24%. cmix closes it with hundreds of specialised models, a dictionary transform for text, and
   an LSTM mixed in (my summary of its design, not from the sources below), at 0.5 to 5 KB/s against the
   twin's roughly 300 KB/s.
3. **Theory.** Gated Linear Networks (Veness et al., 2017 and 2021) show that PAQ-style mixing is a network of
   gated geometric mixers trained by online convex optimisation, with capacity that grows with network size.
   The mixer here is a two-layer instance: three gated neurons and one output neuron.
4. **The current frontier is hybrid.** Nacrith mixes a pretrained transformer with online n-gram predictors and
   an adaptive bias head. The strongest systems all combine a prior learned elsewhere with online adaptation.
   That is the question the next section tests on this model.

What these systems have that this model lacks, in the order I expect them to pay off under the engine's
256-byte call limit:

- A dictionary or word-token transform before modelling. It shortens contexts so that the same eight context
  slots reach further. This is what the paq8hp line and cmix use for text.
- More contexts per bit. A second bit image per bit would double the input budget at little time cost,
  since the cost of a call is dominated by cells executed, not by the call.
- Two inputs per context (logit and a confidence term), as in paq8.
- A recurrent or attention predictor mixed in. This is the costly one and the least natural fit.

## Pretraining

For this model, pretraining means running it over a corpus and keeping the memory. The images do not change:
a host would load the saved words before the first call. RoBird already does this for a 46 KB slice of the
memory (the prior). This experiment asks what the rest of the memory is worth. Measured with `twin p`, which learns the first
`n` bytes of enwik8 and then codes each test text five ways:

- **cold**: empty memory.
- **warm**: pretrained memory, keeps learning.
- **frozen**: pretrained memory, no parameter updates. The recent history and its match table still fill.
- **small**: only the logit tables, mixing weights and refinement tables are kept; slot tables are cleared.
- **prior slice**: only the 23,050 words of a RoBird prior ([FORMAT.md](FORMAT.md)) are kept: logit tables and
  mixing weights, without the refinement tables. This is what `t` writes and `prior=` installs.

Bits per byte, `slots=24 mt=24`. Wiki texts start at byte 95,000,000 of enwik8, after every pretraining
corpus. The book is Pride and Prejudice (Project Gutenberg 1342) from byte 100,000. The licence is the GPL 3
text. Code is 200 KB of Python standard library source.

| test text | cold | warm, 1 MB | warm, 10 MB | warm, 90 MB | frozen, 90 MB | small, 90 MB | prior slice, 10 MB | prior slice, 90 MB |
|---|---|---|---|---|---|---|---|---|
| wiki 2 KB | 4.168 | 1.924 | 1.656 | 1.548 | 1.684 | 3.972 | 4.000 | 4.044 |
| wiki 20 KB | 2.570 | 1.821 | 1.674 | 1.625 | 1.894 | 2.446 | 2.513 | 2.526 |
| wiki 200 KB | 2.037 | 1.704 | 1.565 | 1.500 | 1.796 | 1.968 | 2.019 | 2.021 |
| wiki 2 MB | 1.691 | 1.602 | 1.508 | 1.450 | 1.847 | 1.661 | 1.687 | 1.687 |
| book 2 KB | 3.920 | 2.560 | 2.388 | 2.392 | 2.888 | 3.768 | 3.780 | 3.856 |
| book 20 KB | 2.630 | 2.104 | 2.018 | 2.021 | 2.692 | 2.558 | 2.598 | 2.614 |
| book 200 KB | 1.946 | 1.825 | 1.767 | 1.764 | 2.563 | 1.921 | 1.941 | 1.944 |
| licence 35 KB | 2.064 | 1.718 | 1.650 | 1.605 | 2.137 | 2.011 | 2.040 | 2.051 |
| code 200 KB | 1.257 | 1.209 | 1.208 | 1.214 | 2.788 | 1.248 | 1.246 | 1.256 |

Findings:

1. **Pretraining matters most for short texts.** A 2 KB wiki text drops from 4.17 to 1.55 bits per byte, a
   2 MB one from 1.69 to 1.45. The gain shrinks as the text gets long enough to teach the model itself.
2. **It transfers across domains, with less to give.** The book gains 39% at 2 KB and 9% at 200 KB from wiki
   pretraining. Going from 10 MB to 90 MB of wiki adds nothing for the book: what transfers is general English,
   and 10 MB already holds it. Code gains 3%.
3. **Never freeze.** The frozen model is worse than the adaptive one everywhere, and worse than a cold start
   on anything out of domain beyond a few kilobytes (book 200 KB: 2.56 frozen against 1.95 cold; code: 2.79
   against 1.26). A fixed model is the standard way to deploy a neural language model. For this model the
   online learning is worth more than the corpus.
4. **The knowledge is in the tables, not the weights.** Keeping only the small learned parts (about 73 million
   words, mostly the second refinement table) recovers roughly a tenth to a fifth of the gain. The mixing weights re-learn in a
   few kilobytes; the context statistics do not.
5. **Pretraining never hurt** in these tests, even for code, because the model keeps adapting.
6. **The prior slice gives a few percent, and a larger donor does not improve it.** On the 2 KB wiki text it
   reaches 3.924 from a 1 MB donor (a single spot run), 4.000 from 10 MB and 4.044 from 90 MB, against 4.168
   cold. This agrees with the small gains in [TRANSFER.md](TRANSFER.md), which used a 64 KB donor. A possible
   cause, not tested: the estimator counts saturate on a long donor, so the transferred logits adapt slowly to
   the new text. Capping the counts when a prior is written would test that.

What this suggests for the model:

- A shipped pretrained memory is a real product feature for short inputs, and the natural form is the full
  table, not a distilled set of weights. At `slots=24` that is 0.9 GB; smaller tables trade size for gain and
  that curve is not measured yet.
- Because unused slots are replaced by need, a pretrained table does not block learning a new domain. That is
  the property a frozen neural model lacks and that hybrid systems such as Nacrith add back with online parts.
- The 46 KB prior is cheap to ship and worth a few percent on short texts. The full memory is worth far more
  and costs gigabytes. The untested middle is a prior that also carries a small slot table, for example
  2^12 to 2^16 slots chosen by how often they were used.
- Not measured: full-memory pretraining through the engine (the hosts load and save only the prior slice),
  pretraining corpora other than Wikipedia, and table sizes other than `slots=24`.

## Sources

- [Large Text Compression Benchmark](https://mattmahoney.net/dc/text.html)
- [Hutter Prize](https://www.hutter1.net/prize/index.htm), [records as transcribed by a third party](https://github.com/spicylemonade/HutterPrize), [Epoch AI data](https://epoch.ai/data/hutter-prize)
- [NNCP](https://bellard.org/nncp/), [NNCP v2.1 paper](https://www.bellard.org/nncp/nncp_v2.1.pdf)
- [ts_zip](https://bellard.org/ts_zip/)
- [Nacrith: Neural Lossless Compression](https://arxiv.org/abs/2602.19626)
- [Language Modeling Is Compression](https://arxiv.org/abs/2309.10668), [follow-up on counting parameters](https://arxiv.org/html/2410.05078v1)
- [LLMZip](https://arxiv.org/abs/2306.04050), [FineZip](https://arxiv.org/abs/2409.17141)
- [L3TC](https://arxiv.org/abs/2412.16642)
- [Dynamic Evaluation of Transformer Language Models](https://arxiv.org/pdf/1904.08378), [Character-Level Language Modeling with Deeper Self-Attention](https://arxiv.org/abs/1808.04444)
- [Online Learning with Gated Linear Networks](https://arxiv.org/abs/1712.01897), [Gated Linear Networks](https://ojs.aaai.org/index.php/AAAI/article/view/17202)
- [A Machine Learning Perspective on Predictive Coding with PAQ](https://arxiv.org/pdf/1108.3298)
