"""PCP-OS and Windows fixed-record jobs. Keep interface and mathematical checks separate."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import struct
import subprocess
import tempfile

from direct import ROOT, Engine, MAX, NONE, blocks
from control import image, cell
from reference import Independent, build
from receipt4 import unique
from guest import link, boot, OUT, digest, need
from flow import mutate
import dot32 as dot
import round32 as rnd
import sequence as seq

A,B=dot.IMAGE,rnd.IMAGE
C,D=seq.A,seq.B
CAP=1<<20
TAG="EMP FOLD "


def predict(run,a,b,raw,width,budget):
    calls=spent=accepted=limit=0
    chunk=width
    def finish(phase,status=0,offset=0,value="",out=b""):
        row=dict(phase=phase,status=status,offset=offset,calls=calls,limit=limit,
                 accepted=accepted,steps=str(spent),left=str(budget-spent),
                 value=str(value),output=out.hex())
        header=struct.pack("<7QIII4xQ",len(raw)-accepted,chunk,budget-spent,calls,
                           spent,limit,accepted,phase,status,offset,int(value or 0))
        return row,TAG+(header+out).ljust(328,b"\0").hex()

    def invoke(img,data,probe=False):
        nonlocal calls,spent
        offer=0 if probe else min(CAP,budget-spent)
        w=run(img,data,offer)
        s,pc,cost,n,result=struct.unpack_from("<4IQ",w)
        need(0<=cost<=offer and calls<limit,"resource bounds")
        calls+=1
        spent+=cost
        return s,pc,n,result,w[32:32+n]

    if len(raw)%width:
        return finish(7)
    limit=2
    status,pc,*_=invoke(a,bytes(256),True)
    size=int.from_bytes(a[12:14],"little")
    if ((status,pc)!=(32,16) or a[5]!=1 or size<4 or size+8+width>256):
        return finish(1,status,pc)
    chunk=(248-size)//width*width
    state=bytes(size)
    status,pc,*_=invoke(b,state,True)
    if (status,pc)!=(32,16) or b[5]!=1 or int.from_bytes(b[12:14],"little"):
        return finish(2,status,pc)
    limit=3+(len(raw)+chunk-1)//chunk
    for i in range(0,len(raw),chunk):
        block=raw[i:i+chunk]
        data=(state+struct.pack("<Q",len(block)//width)+block).ljust(256,b"\0")
        status,pc,n,count,new=invoke(a,data)
        target=(i+len(block))//width
        if status or n!=size or count!=target or int.from_bytes(new[-4:],"little")!=target:
            return finish(3,status,pc)
        state=new
        accepted+=len(block)
    status,pc,n,value,_=invoke(b,state)
    if status or n:
        return finish(4,status,pc)
    need(calls==limit and accepted==len(raw),"completion")
    return finish(6,value=value,out=state)


def meaning(a,b,raw):
    if a==A and b==B:
        pairs=list(struct.iter_unpack("<II",raw))
        n=dot.math_dot(pairs)
        if n is None:
            return None
        return dot.state(n,len(pairs)),rnd.nearest(n)
    if a==C and b==D:
        numbers=[x[0] for x in struct.iter_unpack("<Q",raw)]
        q=seq.expected(seq.ZERO,numbers)
        if q is None:
            return None
        return q,int.from_bytes(q[16:24],"little")
    raise ValueError("not an application pair")


def counter(size,narrow=True):
    # A valid but uninformative update. Count only, discarding the records.
    # u32 in the last four bytes can be unaligned. Input extends past it.
    ops=[cell(1,1,k=size-4),cell(5,2,1),cell(3,2,2),cell(1,3,k=size),
         cell(5,4,3),cell(0x10,2,2,4),cell(1,3,k=8),cell(2,5,2)]
    if narrow:
        ops.append(cell(1,6,k=255))
    for k in range(4):
        ops.append(cell(1,1,k=size-4+k))
        if narrow:
            ops.append(cell(0x15,7,5,6))
        ops.extend([cell(0x44,7 if narrow else 5,1),cell(0x19,5,5,3)])
    return image(*ops,cell(0,2),size=256,output=size),image(cell(0),size=size)


def applications():
    yield A,B,b"",1
    yield C,D,b"",1
    yield C,D,seq.raw([0,MAX]),1
    yield C,D,seq.raw([MAX]),1
    yield C,D,seq.raw(range(27))+seq.raw([26]),1
    yield C,D,seq.raw(range(28))+seq.raw([5]),1
    yield C,D,seq.raw([1<<63,MAX]),1
    for pairs,_,_ in rnd.two_stage():
        yield A,B,b"".join(struct.pack("<II",*v) for v in pairs),1
    yield A,B,seq.raw([0x4000000000400000]),1
    yield A,B,seq.raw([1<<32|1|dot.SIGN]),1
    yield A,B,seq.raw([dot.MAX<<32|dot.MAX]),1
    yield A,B,seq.raw([dot.INF]),1
    yield A,B,bytes(168)+seq.raw([dot.NAN]),1
    # 21 pairs in first frame. The final pair cancels the large product.
    p=struct.pack("<II",dot.MAX,dot.MAX)
    q=struct.pack("<II",dot.MAX|dot.SIGN,dot.MAX)
    yield A,B,p+struct.pack("<II",dot.ONE,dot.ONE)*20+q,1
    # Every five terms give exactly 1. Block boundaries and read groups
    # repeatedly split this motif. No host-supplied prior in either driver.
    yield A,B,p+struct.pack("<II",dot.ONE,dot.ONE)+bytes(16)+q,26215


def suite(case,evaluate):
    longest=None
    for a,b,unit,n in applications():
        row=case(a,b,unit,n)
        if n>1:
            longest=row
            need(row["accepted"]==1048600 and int.from_bytes(
                bytes.fromhex(row["output"])[:74],"little")==26215<<298,"large result")
    # Calls are observable even when the charge is zero. Test both
    # stages with a budget just sufficient to complete the previous one.
    for a,b,data in [(A,B,bytes(176)),(C,D,seq.raw(range(28)))]:
        full=case(a,b,data)
        steps=int(full["steps"])
        first=int.from_bytes(evaluate(a,(bytes(80)+seq.raw([21])+bytes(168)) if a==A
                                     else seq.frame(seq.ZERO,range(27)),CAP)[8:12],"little")
        for limit in [0,1,first-1,first,first+1,steps-1,steps]:
            result=case(a,b,data,budget=limit)
            if limit<steps:
                need(result["status"]==32 and result["left"]=="0","late credit")
            else:
                need(result["value"]==full["value"] and result["left"]=="0","exact credit")

    # Shape and reply vetoes. Both scalar and stored count must agree
    # with the owner even if a different program validated and returned.
    for a,b in [(b"",B),(A,b""),(B,A),(A,D),(A,A),(C,B),(A,image(cell(0),size=80,output=1)),
                (image(cell(0),size=256,output=3),D),
                (image(cell(0),size=256,output=248),D),
                (image(cell(0),size=256,output=241),D)]:
        r=case(a,b,b"")
        need(r["phase"] in (1,2) and r["steps"]=="0","shape")
    for new in [mutate(C,82,1,0),mutate(C,81,1,0)]:
        r=case(new,D,seq.raw([2,5]))
        need(r["phase"]==3 and r["status"]==0 and r["accepted"]==0,"count veto")
    r=case(C,image(cell(0x23),cell(0),size=32),seq.raw(range(28)))
    need(r["phase"]==4 and r["status"]==37 and r["accepted"]==224,"finish veto")
    r=case(C,image(cell(0),size=32),seq.raw([1,9]))
    need(r["phase"]==6 and r["value"]=="0","valid but wrong finish")
    # Size extremes and unaligned state offsets. Data lengths straddle
    # the read buffer boundary and include partial records.
    bad,final=counter(247,False)
    veto=case(bad,final,b"x",256,1)
    need(veto["phase"]==3 and veto["status"]==33 and veto["accepted"]==255,
         "unmasked store")
    for size,width in [(4,244),(247,1),(11,3),(4,1),(240,8),(63,17)]:
        a,b=counter(size)
        per=(248-size)//width
        for records in [0,1,per*256-1,per*256,per*256+1]:
            r=case(a,b,b"\x85"*width,records,width,guest=records<=1 or size in (11,247))
            need(r["phase"]==6 and int.from_bytes(bytes.fromhex(r["output"])[-4:],
                 "little")==records,("counter",size,width,records,r))
        if width>1:
            r=case(a,b,b"\xff"*(width-1),width=width)
            need(r["phase"]==7 and not r["calls"],"partial record")
    for k in range(1,8):
        need(case(A,B,bytes(168+k))["phase"]==7,"truncated pair")
    for n in (21*256-1,21*256,21*256+1):
        r=case(A,B,struct.pack("<II",dot.ONE,dot.ONE),n,guest=False)
        need(r["phase"]==6 and r["accepted"]==8*n,"group boundary")
    r=case(A,B,bytes(8*(21*256))+seq.raw([dot.NAN]),guest=False)
    need(r["phase"]==3 and r["accepted"]==8*(21*256),"late malformed input")
    for n in [27*256,27*256+1]:
        r=case(C,D,seq.raw([*range(n),n-1]),guest=False)
        need(r["phase"]==3 and r["accepted"]==8*(27*256),"duplicate")
    return longest


def run(work):
    asm=Engine(compact=True)
    rust=Independent(build(False))
    checked=processes=0
    phases=Counter()
    responses=[]
    stream=bytearray()
    h=sha256()
    need([sha256(v).hexdigest() for v in (A,B,C,D)]==[dot.PIN,rnd.PIN,*seq.PINS],
         "application identity")
    need((ROOT/"mathematics/pairs.bin").read_bytes()==seq.raw([0x3f8000003f800001,0x3f7ffffe33800001]),
         "rounding input")
    def evaluate(img,data,fuel):
        nonlocal checked
        reply=asm.run(img,data,fuel)
        need(reply==rust.run(img,data,fuel),"evaluator disagreement")
        if checked%509==0:
            need(reply==blocks.run(img,data,fuel).encode(),"model disagreement")
        checked+=1
        return reply

    with tempfile.TemporaryDirectory(dir=OUT) as temp:
        folder=Path(temp)
        exe=OUT/"empfold.exe"
        paths=[folder/f for f in ["a.emp","b.emp","record data.bin"]]
        def launch(rc,*args):
            nonlocal processes
            p=subprocess.run([exe,*args],cwd=temp,stdin=subprocess.DEVNULL,
                             capture_output=True,timeout=60)
            processes+=1
            need(p.returncode==rc,(p.returncode,rc,p.stdout[:250],p.stderr[:180]))
            if rc==2:
                need(p.stderr and not p.stdout,"transport")
                return
            need(not p.stderr,"stderr")
            if args==("--help",):
                need(b"empfold" in p.stdout,"help")
                return
            return json.loads(p.stdout,object_pairs_hook=unique)

        def case(a,b,data,repeat=1,width=8,budget=MAX,guest=True):
            raw=data*repeat
            for path,value in zip(paths,[a,b,raw]):
                path.write_bytes(value)
            expected,line=predict(evaluate,a,b,raw,width,budget)
            ok=expected["phase"]==6
            row=launch(int(not ok),*paths,str(width),str(budget))
            need(row==expected,("job",processes,expected,row))
            phases[row["phase"]]+=1
            need(int(row["steps"])+int(row["left"])==budget,"credit")
            if not ok:
                need(row["value"]==row["output"]=="","published on failure")
            if width==8 and len(raw)%8==0 and budget==MAX and (a,b) in ((A,B),(C,D)):
                ref=meaning(a,b,raw)
                need((ref is None and not ok and row["status"]==37) or
                     (ok and (bytes.fromhex(row["output"]),int(row["value"]))==ref),"application")
            request=struct.pack("<IIQIII4x",len(data),repeat,budget,width,len(a),len(b))+a+b+data
            h.update(request+line.encode())
            if guest:
                responses.append(line)
                stream.extend(request)
            return row

        longest=suite(case,evaluate)
        launch(0,"--help")
        launch(2,*paths,"1")
        launch(2,*paths,"1","1","extra")
        for bad in ["","-1","1.0"," 1",str(MAX+1),"0"*21]:
            launch(2,*paths,"1",bad)
            launch(2,*paths,bad,"1")
        for bad in ["0","245",str(MAX)]:
            launch(2,*paths,bad,"1")
        for path in paths:
            old=path.read_bytes()
            path.unlink()
            launch(2,*paths,"8","0")
            path.write_bytes(old)
        paths[0].write_bytes(bytes(8209))
        launch(2,*paths,"8","0")
    need(set(phases)=={1,2,3,4,6,7} and longest,"coverage")
    (OUT/"fold.rows").write_bytes(stream)
    flat=OUT/"compact.bin"
    elf=link("fold","pcpos/fold.s",flat)
    need(elf.read_bytes().count(stream)==1,"fixture identity")
    doc=dict(elf=digest(elf),engine=digest(flat),rows=digest(OUT/"fold.rows"),
             trace=h.hexdigest(),tasks=sum(phases.values()),processes=processes,
             agreements=checked,phases=dict(sorted(phases.items())),large=longest,
             guest_requests=len(responses))
    print("Host",doc,flush=True)
    if work:
        guest=boot(work.resolve(),elf,label=TAG,capture=len(responses),limit=300)
        need(guest["responses"]==responses,"guest replies")
        doc.update(guest)
        print("PCP-OS",len(responses),"matched")
    (OUT/("fold-live.json" if work else "fold-build.json")).write_bytes(
        (json.dumps(doc,indent=2)+"\n").encode())


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--work",type=Path)
    run(p.parse_args().work)
