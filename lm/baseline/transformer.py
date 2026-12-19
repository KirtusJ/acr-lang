"""Neural reference point: a byte-level transformer trained online, in one pass, on the CPU.

Estimates cross-entropy over complete batches. It does not emit a compressed stream.
Weights update after each batch and incomplete tails are omitted. The file is cut into `streams` contiguous parts that
advance together; each step predicts the next `step` bytes of every part from the `ctx` bytes before them.

Usage: transformer.py <file> <bytes> [d=128] [layers=3] [streams=32] [step=128] [ctx=128] [lr=0.002] [threads=2]
"""
import json
import math
import sys
import time

import torch
import torch.nn as nn
import torch.nn.functional as F


class Block(nn.Module):
    def __init__(self, d, heads):
        super().__init__()
        self.n1, self.n2 = nn.LayerNorm(d), nn.LayerNorm(d)
        self.att = nn.MultiheadAttention(d, heads, batch_first=True)
        self.ff = nn.Sequential(nn.Linear(d, 4 * d), nn.GELU(), nn.Linear(4 * d, d))

    def forward(self, x, mask):
        h = self.n1(x)
        x = x + self.att(h, h, h, attn_mask=mask, need_weights=False)[0]
        return x + self.ff(self.n2(x))


class Model(nn.Module):
    def __init__(self, d, layers, window):
        super().__init__()
        self.emb, self.pos = nn.Embedding(257, d), nn.Embedding(window, d)
        self.blocks = nn.ModuleList(Block(d, 4) for _ in range(layers))
        self.norm, self.out = nn.LayerNorm(d), nn.Linear(d, 256)
        self.register_buffer("mask", torch.triu(torch.ones(window, window, dtype=torch.bool), 1))

    def forward(self, x):
        h = self.emb(x) + self.pos(torch.arange(x.shape[1]))
        for b in self.blocks:
            h = b(h, self.mask[:x.shape[1], :x.shape[1]])
        return self.out(self.norm(h))


def main():
    path, n = sys.argv[1], int(sys.argv[2])
    o = dict(d=128, layers=3, streams=32, step=128, ctx=128, lr=0.002, threads=2)
    o.update({k: type(o[k])(v) for k, v in (a.split("=") for a in sys.argv[3:])})
    torch.set_num_threads(o["threads"])
    torch.manual_seed(1)
    data = open(path, "rb").read(n)
    S, T, K = o["streams"], o["step"], o["ctx"]
    if min(S, T, K) < 1 or len(data) < S * T:
        raise ValueError("positive streams, step, ctx and at least one complete batch required")
    part = len(data) // S
    steps = part // T
    used = S * steps * T
    buf = torch.tensor(list(data[:S * part]), dtype=torch.long).view(S, part)
    pad = torch.full((S, K + 1), 256, dtype=torch.long)       # 256 = nothing seen yet
    buf = torch.cat([pad, buf], 1)
    model = Model(o["d"], o["layers"], K + T)
    opt = torch.optim.Adam(model.parameters(), lr=o["lr"], betas=(0.9, 0.99))
    bits, t0 = 0.0, time.time()
    for i in range(steps):
        lo = i * T
        x = buf[:, lo + 1:lo + 1 + K + T]                     # context and the bytes before each target
        y = buf[:, lo + K + 1:lo + K + 1 + T]
        logits = model(x)[:, K - 1:K - 1 + T]
        loss = F.cross_entropy(logits.reshape(-1, 256), y.reshape(-1), reduction="sum")
        bits += loss.item() / math.log(2)
        opt.zero_grad()
        (loss / (S * T)).backward()
        nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        opt.step()
        if (i + 1) % 50 == 0:
            done = (i + 1) * S * T
            print("%d bytes, %.4f bpc so far, %.0f s" % (done, bits / done, time.time() - t0), file=sys.stderr, flush=True)
    print(json.dumps(dict(bytes=used, estimated_bytes=int(bits / 8), bpc=round(bits / used, 4), seconds=round(time.time() - t0),
                          parameters=sum(p.numel() for p in model.parameters()), **o)))


if __name__ == "__main__":
    main()
