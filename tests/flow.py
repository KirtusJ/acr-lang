"""Exercise the shared two-stage adapter with real files and an offline guest."""
import argparse
import json
import os
import random
import struct
import subprocess
import tempfile
from hashlib import sha256
from pathlib import Path

from direct import ROOT, Engine, blocks, MAX, NONE
from reference import Independent, build
from receipt4 import unique
from guest import link, boot, OUT, digest, need

D = ROOT/"examples/flow"
A = (D/"decimal.emp").read_bytes()
B = (D/"aggregate.emp").read_bytes()
CAP = 1<<20
TAG = "EMP FLOW "
W = (4013,1805)


def mutate(buf, cell, byte, value):
    i = 16+8*(cell-1)+byte
    need(buf[i]!=value,"no mutation")
    return buf[:i]+bytes([value])+buf[i+1:]


def decimal(data):
    if not data:
        return bytes(32)
    if not data.endswith(b"\n"):
        return None
    fields = data[:-1].split(b"\n")
    if any(len(t)>10 or not t.isdigit() or int(t)>=1<<32 or str(int(t)).encode()!=t for t in fields):
        return None
    v = list(map(int,fields))
    return struct.pack("<4Q",len(v),sum(v),min(v),max(v))


def frame(initial,data):
    return (initial+bytes([len(data),int(not data)])+data).ljust(144,b"\0")


def summary(phase, status, offset, calls, limit, accepted, spent, remaining, state=b""):
    return dict(phase=phase,status=status,offset=offset,calls=calls,limit=limit,
                accepted=accepted,steps=str(spent),left=str(remaining),output=state.hex())


def oracle(run, a, b, data, width, budget):
    states = [bytes(32)]*2
    accepted=spent=calls=0
    limit=4+2*((len(data)+width-1)//width)
    def fail(phase,r):
        return summary(phase,r[0],r[1],calls,limit,accepted,spent,budget-spent)
    for i,(img,n,m) in enumerate(((a,144,256),(b,256,32))):
        calls+=1
        r=struct.unpack_from("<4IQ",run(img,bytes(n),0))
        if r[:3]!=(32,16,0) or img[5]!=1 or int.from_bytes(img[12:14],"little")!=m:
            return fail(i+1,r)
    while True:
        block=data[accepted:accepted+width]
        request=frame(states[0],block)
        new=[]
        for i,img in enumerate((a,b)):
            calls+=1
            wire=run(img,request,min(CAP,budget-spent))
            status,offset,cost,n,m=struct.unpack_from("<4IQ",wire)
            spent+=cost
            if status or n!=(256,32)[i] or (m!=wire[64] or m>55 if i==0 else m!=count):
                return fail(i+3,(status,offset))
            new.append(wire[32:64])
            count=m
            request=states[1]+wire[64:]
        states=new
        if not block:
            break
        accepted+=len(block)
    need(calls==limit and spent<=budget,"accounting")
    return summary(6,0,0,calls,limit,accepted,spent,budget-spent,states[1])


def receipt(row,size,width):
    d=struct.pack("<7QIII4x32s",size-row["accepted"],width,int(row["left"]),row["calls"],
                  int(row["steps"]),row["limit"],row["accepted"],row["phase"],
                  row["status"],row["offset"],bytes.fromhex(row["output"]))
    return TAG+d.ljust(288,b"\0").hex()


def sample():
    # Includes EOF probes and a split after every possible byte.
    short=b"1\n"
    data=b"4294967295\n1\n2000\n0\n"+b"5\n"*50
    yield A,B,b"",1,110,MAX
    yield A,B,b"0\n",55,110,MAX
    yield A,B,b"0\n",57,109,MAX
    yield A,B,b"1\n",56,3,MAX
    yield A,B,data,1,1,MAX
    yield A,B,b"4294967295\n",5,10,MAX
    for s in [b"1",b"00\n",b"\n",b"\x001\n",b"1\r\n",b"4294967296\n"]:
        yield A,B,data+s,1,30,MAX
    # Last step of A, between stages, during B and during EOF.
    for fuel in [0,642,643,644,1779,1780,2382,2383,3527,3528]:
        yield A,B,short,1,2,fuel
    # First stage returns the wrong scalar. Second stage returns the wrong
    # scalar, traps or silently increments the sum by 1 per value.
    yield mutate(A,83,1,0),B,short,1,2,MAX
    yield A,mutate(B,47,1,0),short,1,2,MAX
    yield A,mutate(B,36,0,17),short,1,2,MAX
    yield A,mutate(B,37,3,9),b"3\n7\n",1,4,MAX
    yield A[:11],B,short,1,2,MAX
    yield A,B[:-1],short,1,2,MAX
    yield A,A,short,1,2,MAX
    # Exact 1 MiB. Generate from a short on-disk fixture in the guest.
    yield A,B,b"1234567\n",131072,110,MAX


def tests(driver):
    need(len(A)==680 and len(B)==392 and (blocks.decode(A).bound,blocks.decode(B).bound)==W,
         "program identity or W")
    for img,h in [(A,"96619580338a6685fd925ba9bb8e86e79fee74b6853217e7bdb6604d46e48580"),
                  (B,"46d7857e5f5199008b3cc8bb729e93c63a7ef015a8e995b3b663ac9006c9e01b")]:
        need(sha256(img).hexdigest()==h,"image digest")
    count=0
    def verify(img,data,expect=37,fuel=CAP):
        nonlocal count
        y=driver(img,data,fuel)
        need(y[0]==expect and (not expect or not any(y[32:])),(expect,y[:32].hex(),data.hex()))
        count+=1
        return y
    # Every padding length, one nonzero probe per unused byte.
    for i in range(110):
        for j in range(i,110):
            x=bytearray(frame(bytes(32),b"1\n"*(i//2)+b"1"*(i%2)))
            x[34+j]=1
            verify(A,bytes(x))
    for i in range(56):
        x=bytearray(256)
        x[32]=i
        for j in range(33+4*i,256):
            x[j]=255
            verify(B,bytes(x))
            x[j]=0
    for i in range(111,256):
        verify(A,bytes(32)+bytes([i])+bytes(111))
    for i in range(56,256):
        verify(B,bytes(32)+bytes([i])+bytes(223))
    for i in [0,1,2,255]:
        for n in [0,1,110]:
            if i!=int(not n):
                verify(A,bytes(32)+bytes([n,i])+bytes(110))
    for i in range(8,32):
        x=bytearray(frame(bytes(32),b"1\n"))
        x[i]=1
        verify(A,bytes(x))
    for n in [2**32+1,MAX]:
        verify(A,frame(struct.pack("<Q24x",n),b"\n"))
    for c,s in [(MAX,0),(MAX-1,MAX)]:
        verify(B,struct.pack("<QQQQBI219x",c,s,0,1,1,1),33)
    for n in range(56):
        d=bytes(32)+bytes([n])+bytes(223)
        y=verify(B,d,0)
        need(int.from_bytes(y[8:12],"little")==1145-8*n,"steps by count")
    return count

def files(work):
    native=Engine(compact=True)
    rust=Independent(build(False))
    total=checked=0
    rows=bytearray()
    responses=[]
    def driver(i,d,b):
        nonlocal checked
        x=native.run(i,d,b)
        need(x==rust.run(i,d,b),"machine disagreement")
        checked+=1
        return x
    tests_count=tests(driver)
    print("Frame checks",tests_count,flush=True)
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        folder=Path(tmp)
        exe=OUT/"empflow.exe"
        paths=[folder/name for name in ["a.emp","b.emp","input table.txt"]]
        def launch(rc,*args):
            nonlocal total
            p=subprocess.run([exe,*args],cwd=tmp,stdin=subprocess.DEVNULL,capture_output=True,timeout=40)
            total+=1
            need(p.returncode==rc,(rc,p.returncode,args,p.stdout,p.stderr))
            if rc==2:
                need(p.stderr and not p.stdout,"host error")
                return
            need(not p.stderr,"stderr")
            if args==("--help",):
                need(b"Emperor" in p.stdout,"help")
                return
            return json.loads(p.stdout,object_pairs_hook=unique)
        def case(a,b,unit,n,width,budget,guest=True):
            data=unit*n
            for path,v in zip(paths,(a,b,data)):
                path.write_bytes(v)
            expected=oracle(driver,a,b,data,width,budget)
            success=expected["phase"]==6
            row=launch(int(not success),*paths,str(width),str(budget))
            need(row==expected,(row,expected,len(data),width))
            need(int(row["left"])+int(row["steps"])==budget,"credit balance")
            if a==A and b==B and budget==MAX:
                out=decimal(data)
                need(success==(out is not None) and (out is None or row["output"]==out.hex()),
                     ("meaning",data[:110],len(data),row))
            if guest:
                rows.extend(struct.pack("<IIQIII4x",len(unit),n,budget,width,len(a),len(b))+a+b+unit)
                responses.append(receipt(row,len(data),width))
            return row
        for index,args in enumerate(sample()):
            row=case(*args)
            if index==25:
                need(row["output"]==struct.pack("<4Q",2,2,3,7).hex(),"wrong sum control")
            if index==29:
                print("One MiB",row,flush=True)
        launch(0,"--help")
        launch(2,*paths,"1")
        launch(2,*paths,"1","123","extra")
        for bad in ["","-1","1.0"," 1","18446744073709551616","1"*21]:
            launch(2,*paths,"1",bad)
            launch(2,*paths,bad,"1")
        for bad in ["0","111",str(MAX),"4294967297"]:
            launch(2,*paths,bad,"1")
        for k in range(3):
            m=paths.copy()
            m[k]=folder/"missing"
            launch(2,*m,"110","1048576")
            m[k]="NUL"
            launch(2,*m,"1","0")
        paths[0].write_bytes(bytes(8209))
        launch(2,*paths,"1","1")
        rng=random.Random(2701)
        sequence=[0,1,2**31-1,2**31,2**32-1]+[rng.getrandbits(32) for _ in range(53)]
        text=b"".join(str(n).encode()+b"\n" for n in sequence)
        for width in range(1,111):
            case(A,B,text,1,width,MAX,False)
        # Malformed last byte after more than one refill. A successful
        # application with matching count can still return the wrong sum.
        for width in [1,7,110]:
            late=case(A,B,b"1\n"*(512*width)+b"3",1,width,MAX,False)
            need(late["phase"]==3 and late["status"]==37 and not late["output"],"late input")
        for width in [1,79,110]:
            for tail in [-1,0,1]:
                size=width*512+tail
                seq=b"0\n"*(size//2-size%2)+b"11\n"*(size%2)
                need(len(seq)==size,"refill boundary")
                ok=case(A,B,seq,1,width,MAX,False)
                case(A,B,seq,1,width,int(ok["steps"]),False)
                rejected=case(A,B,seq,1,width,int(ok["steps"])-1,False)
                need(rejected["phase"]==4 and rejected["accepted"]==len(seq)
                     and rejected["status"]==32 and not rejected["output"],"late budget")
    print("Files",total,"calls across both implementations",checked,"guest cases",len(responses),flush=True)
    (OUT/"flow.rows").write_bytes(rows)
    flat=OUT/"compact.bin"
    elf=link("flow","pcpos/flow.s",flat)
    need(elf.read_bytes().count(rows)==1,"fixture identity")
    ids=dict(elf=digest(elf),engine=digest(flat),rows=digest(OUT/"flow.rows"),
             calls=checked,files=total,frames=tests_count)
    if work:
        doc=boot(work.resolve(),elf,label=TAG,capture=len(responses))
        need(doc["responses"]==responses,"guest differs")
        (OUT/"flow-live.json").write_text(json.dumps(dict(ids,**doc),indent=2)+"\n",
                                           encoding="utf8",newline="\n")
        print("PCP-OS matched",len(responses))
    return ids,responses


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--work",type=Path)
    files(p.parse_args().work)
