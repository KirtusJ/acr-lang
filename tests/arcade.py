"""Optional review of PR 3 at the pinned revision. No program generator or game server."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import argparse
import json
import random
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"tools"))
from guest import OUT, need, link, boot, digest
from native import Engine
import blocks

REV = "3068a5df7682c61cc92c9cadc00d221e21f23227"
PINS = {
    "move": "614086bc34a8bb6a688fc68e25c6d9e7bdb100a8eb7ccfd8fbece8d471381342",
    "raster": "855166aaa5fbcd50f17f86136a56bd8e8e62b20ece47c0f253e8e8dae6ae60c1",
    "snake": "e8e4964a9bf9daf43e57b83fffb38d01d28507c2542f3a2837424c2ff9e1de19",
}
START = [105,104,103,102,101,100,116,132,148,149,150,151]
FRUIT = 108
CAP = 1 << 20
N = 224
DIR = [(1,0),(0,1),(-1,0),(0,-1)]
# Close a directed cycle up column zero. All other columns snake by row.
PATH = [16*y+x for y in range(14) for x in (range(15,0,-1) if y%2 else range(1,16))]
PATH += list(range(208,-1,-16))
NEXT = dict(zip(PATH, PATH[1:]+PATH[:1]))
need(sorted(PATH)==list(range(N)), "coverage")


def load(name):
    data = subprocess.check_output(["git","-c","safe.directory="+ROOT.as_posix(),
             "cat-file","blob",REV+":examples/arcade/"+name+".emp"],cwd=ROOT)
    need(sha256(data).hexdigest()==PINS[name], "image pin")
    (OUT/("arcade_"+name+".emp")).write_bytes(data)
    return data


def move(w,h,i,d):
    dx,dy = DIR[d]
    x,y = i%w+dx, i//w+dy
    return y*w+x if 0<=x<w and 0<=y<h else 255


def pixels(body):
    a = bytearray(N)
    for i,t in enumerate(body,1):
        a[t] = i
    return bytes(a)


def step(a,f,t,s):
    need(0<len(a)<N and f not in a and len(set(a))==len(a) and
         all(0<=x<N for x in [*a,f,s]) and (t==255 or 0<=t<N),"preparation")
    if t==255 or t in a[:-1]:
        return 2, a, f
    if t!=f:
        return 0, [t]+a[:-1], f
    b = [t]+a
    gaps = set(range(N))-set(b)
    if not gaps:
        return 3,b,255
    return 1,b,min(gaps,key=lambda x:(x-s)%N)


class Match:
    def __init__(self):
        self.engine = Engine(compact=True)
        self.images = {k:load(k) for k in PINS}
        self.counts = Counter()
        self.js = []

    def run(self,k,data,definition=False):
        image = self.images[k]
        self.counts[k] += 1
        response = self.engine.run(image,data)
        if definition:
            need(blocks.run(image,data,CAP).encode()==response,"model "+k)
        status,off,steps,size,val,bound,zero = struct.unpack_from("<4I Q II", response)
        need(status==0 and off==0xffffffff and 0<steps<=bound<=CAP and zero==0,
             "receipt "+k)
        need(size=={"move":0,"snake":226,"raster":224}[k] and
             not any(response[32+size:]),"size or padding")
        return val,response

    def snake(self,a,f,t,s,definition=False):
        d = bytes([t,len(a),f,s]+a).ljust(228,b"\0")
        val,out = self.run("snake",d,definition)
        e,b,g = step(a,f,t,s)
        need(val==e,"event")
        if e!=2:
            need(out[32:]==bytes([len(b),g]+b).ljust(256,b"\0"),"snake state")
        return e,b,g,out

    def turn(self,a,f,d,s,definition=False,export=False):
        t,_ = self.run("move",bytes([16,14,a[0],d]),definition)
        need(t==move(16,14,a[0],d),"direction")
        e,b,g,one = self.snake(a,f,t,s,definition)
        v,two = self.run("raster",bytes([len(b)]+b).ljust(225,b"\0"),definition)
        need(v==len(b) and two[32:256]==pixels(b),"raster")
        if export:
            self.js.append([[a,f,d,s],[e,b,g,list(pixels(b))]])
        return e,b,g,["EP3 "+line.hex() for line in (one,two)]

    def path(self,rng=None):
        a,f,prev = START,FRUIT,0
        turns,trace = bytearray(),[]
        while len(a)<N:
            i = a[0]
            j = 89 if not turns else NEXT[i]
            d = DIR.index((j%16-i%16,j//16-i//16))
            need(d!=(prev+2)%4,"reversal")
            prev = d
            s = NEXT[j] if rng is None else rng.randrange(N)
            turns.extend((d,s))
            e,a,f,lines = self.turn(a,f,d,s,rng is None,rng is None)
            trace.extend(lines)
            need(e!=2 and len(turns)<=2*sum(range(1,213)),"collision or delay")
            if len(turns)<42:
                need(len(a)==12 and f==FRUIT,"unexpected opening")
            if len(turns)==42:
                need(len(a)==13 and a[0]==FRUIT,"first growth")
            if len(turns)==24:
                need(all(NEXT[x]==y for x,y in zip(a[1:],a)),"alignment")
        need(e==3 and f==255 and set(a)==set(PATH),"victory")
        return turns,trace


def driver(m, work):
    turns,trace = m.path()
    need(len(turns)==464 and len(trace)==464,"opening")
    (OUT/"arcade.turns").write_bytes(turns)
    elf = link("arcade","tests/arcade.s",OUT/"compact.bin")
    need(all(elf.read_bytes().count(x)==1 for x in [*m.images.values(),turns]),"data identity")
    result = dict(commit=REV, engine=digest(OUT/"compact.bin"), images=PINS,
                  turns=digest(OUT/"arcade.turns"), elf=digest(elf),
                  trace=sha256(("\n".join(trace)+"\n").encode()).hexdigest())
    saved = json.loads((ROOT/"evidence/arcade.json").read_bytes())
    need(all(saved[k]==v for k,v in result.items()),"pinned replay")
    if work is not None:
        record = boot(work.resolve(),elf,label="EP3 ",capture=len(trace))
        actual = record.pop("responses")
        need(trace==actual,"guest replay")
        result.update(record)
        (OUT/"arcade-live.json").write_bytes((json.dumps(result,indent=2)+"\n").encode())
    print(json.dumps(result),flush=True)


def controls(m):
    # First proposal. Going east, then continuously eating preserves the bend.
    a,f = START,FRUIT
    for turn in range(1,25):
        d = (0 if turn<=6 else 1 if turn==7 else 2)
        e,a,f,_ = m.turn(a,f,d,NEXT[move(16,14,a[0],d)],True,True)
        if e==2:
            break
    need(e==2 and turn==18 and 116 in a[:-1],"bad path")
    for a,f,d,s,event in [
        ([17,16,32,33],7,1,4,0),      # entering vacated tail
        ([17,16,32,33,34],7,1,4,2),   # same cell still occupied
        ([0,1],10,3,0,2),              # wall
        ([222,221],223,0,221,1),       # spawn crosses seam
        ([7],8,0,0,1),
    ]:
        need(m.turn(a,f,d,s,True,True)[0]==event,"targeted case")
    for i in range(N):
        # All four headings at every tile for selected segment lengths.
        a = PATH[i:]+PATH[:i]
        for n in (1,2,3,4,11,12,13,35,36,37,63,64,127,128,129,222,223):
            for d in range(4):
                m.turn(a[:n],a[n],d,(i+1)%N,export=n==223)
    seed = random.Random(1234)
    turns,_ = m.path(seed)
    print("seeded victory",len(turns)//2)
    data = bytes([2,0,224]).ljust(225,b"\0")
    bad = m.engine.run(m.images["raster"],data)
    need(bad[0]==36 and not any(bad[32:]),"invalid raster")
    for w in range(1,255):
        for h in range(1,254//w+1):
            for t in range(w*h):
                for d in range(4):
                    val,_ = m.run("move",bytes([w,h,t,d]))
                    need(val==move(w,h,t,d),"grid")
    print("native success comparisons",dict(m.counts))
    (OUT/"arcade-js.json").write_bytes(json.dumps(m.js,separators=(",",":")).encode())
    print("JS input records",len(m.js))


if __name__=="__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--work",type=Path)
    p.add_argument("--all",action="store_true")
    args = p.parse_args()
    m = Match()
    driver(m,args.work)
    if args.all:
        controls(m)
