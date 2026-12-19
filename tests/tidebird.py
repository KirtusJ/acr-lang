"""Optional downstream check of PR #2, pinned to its original tree.

Only read the immutable chart and image. Do not import PR code or evaluate HTML.
"""
from collections import deque
from hashlib import sha256
from pathlib import Path
import argparse
import json
import random
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from stream import pack, package, decode
from native import Engine
from guest import need
from receipt4 import unique
import blocks

REV = "03b8e3f3901af794a83fe776c25dcf3c0904d249"
HTML = "dc846dc71216abc3e262d483b25c6454e0f97a87cb3a0e18598264dbddcf3d1a"
BINARY = "6e53381a85e7b3a7f8696390f42220f0e840b9c9cb2e74c3b6aee74bf6135542"
BOUND = 22826
BORDER = {i for i in range(121) if i//11 in (0,10) or i%11 in (0,10)}


def load(file,h):
    arg = REV+":examples/tidebird/"+file
    b = subprocess.check_output(["git","-c","safe.directory="+ROOT.as_posix(),"cat-file","blob",arg],
                                cwd=ROOT)
    need(sha256(b).hexdigest()==h,"pin")
    return b


def verify(board,goal,pages):
    need(len(board)==121 and max(board)<=3 and not any(board[i] for i in BORDER),"chart")
    need(type(goal) is int and 0<=goal<121 and board[goal]==3 and len(pages)==7 and {len(p) for p in pages}=={242},"shape")
    distance,*moves,hint = pages
    roots = {goal,goal+121}
    neighbors = {}
    for s in range(242):
        k,p = divmod(s,121)
        row = [0]*5
        if board[p] & (1<<k):
            for j,delta in enumerate((-11,1,11,-1,0)):
                q = p+delta
                if board[q] & (2>>k):
                    row[j] = q+(1-k)*121
        neighbors[s] = row

    # Every legal transition reverses. Distances from both exits give
    # distances to them. This tests closure even of the omitted component.
    queue = deque(sorted(roots))
    labels = {k:1 for k in roots}
    while queue:
        s = queue.popleft()
        for t in neighbors[s]:
            if not t:
                continue
            need(s in neighbors[t],"asymmetry")
            if t not in labels:
                labels[t] = labels[s]+1
                queue.append(t)
    for s in range(242):
        need(distance[s]==labels.get(s,0),"distance")
        need([page[s] for page in moves]==(neighbors[s] if s in labels else [0]*5),"transition")
        if s in roots or s not in labels:
            need(hint[s]==0,"terminal hint")
        else:
            t = hint[s]
            need(t and t in neighbors[s] and labels[t]+1==labels[s],"hint")
    return len(labels)


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--work",type=Path)
    ap.add_argument("--random",type=int,default=20)
    a=ap.parse_args()
    need(0<=a.random<=1000,"stress count")
    raw=load("Tidebird.html",HTML).decode("utf8")
    lines=[s for s in raw.splitlines() if s.startswith("const levels=")]
    need(len(lines)==1 and lines[0].endswith(";"),"embedded charts")
    levels=json.loads(lines[0][len("const levels="):-1],object_pairs_hook=unique)
    need(len(levels)==5,"islands")
    buf=load("tidebird.acr",BINARY)
    base,fast=Engine(True),Engine(compact=True)
    queue,answers,stats=[],[],[]
    rng=random.Random(113)
    for trial in range(len(levels)+a.random):
        embedded=trial<len(levels)
        if embedded:
            row=levels[trial]
            need(len(row["pages"])==7,"embedded page count")
            board,goal=bytes(row["board"]),row["goal"]
        else:
            data=bytearray(0 if i in BORDER else rng.randrange(4) for i in range(121))
            goal=rng.choice(sorted(set(range(121))-BORDER))
            data[goal]=3
            board=bytes(data)
        pages,counts=[],set()
        for page in range(7):
            data=board+bytes([goal,page])
            b=base.run(buf,data,BOUND)
            need(fast.run(buf,data,BOUND)==b and b[:4]==bytes(4),"engine difference or trap")
            need(int.from_bytes(b[12:16],"little")==242 and b[274:]==bytes(14),"page size")
            need(int.from_bytes(b[24:32],"little")==BOUND,"structural bound")
            counts.add(int.from_bytes(b[16:24],"little"))
            pages.append(b[32:274])
            if embedded:
                need(blocks.run(buf,data,BOUND).encode()==b,"definition")
                need(b[32:274]==bytes.fromhex(row["pages"][page]),"static table")
                queue.append((data,BOUND))
                answers.append(b)
        reached=verify(board,goal,pages)
        need(counts=={reached},"reachable count")
        if embedded:
            start=row["start"]
            need(type(start) is int and 0<start<121 and pages[0][start]>1,"launch")
            stats.append([reached,pages[0][start]-1])
            for page in (0,6):
                wrong=[bytearray(x) for x in pages]
                wrong[page][start]=0
                try:
                    verify(board,goal,wrong)
                except RuntimeError:
                    continue
                raise ValueError("mutation escaped")
    report=dict(revision=REV,charts=stats,random=a.random,alterations=10,
                responses=sha256(b"".join(answers)).hexdigest())
    if a.work:
        d=package(buf,pack(queue),"tidebird",a.work)
        need([decode(line) for line in d["responses"]]==answers,"guest response")
        report.update({k:v for k,v in d.items() if k!="responses"})
    print(json.dumps(report))


if __name__=="__main__":
    main()
