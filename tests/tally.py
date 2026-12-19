"""B6. Two consumers share the fragment sequence. The guest carries its own state."""
import argparse
import json
import struct
from hashlib import sha256
from pathlib import Path
from zlib import crc32

from pilot import LIB, CAP, OUT, need, expected, unique, pack, package, decode, Engine, blocks
from guest import link, boot, digest

D = LIB/"stream"
PIN = "96ae543983531633cd4aa1535ca0ef0f46147526c2d9658087785cd462abfa64"
MAX = (1<<64)-1


def encode(v):
    bs = []
    while v>=128:
        bs.append((v&127)|128)
        v >>= 7
    return bytes([*bs,v])


def fragments():
    # A known list of numbers is the oracle. No decoder shared with the image.
    values = [0,127,128,16383,16384,MAX,0,2,1,1<<63]*54
    raw = b"".join(map(encode,values))
    cuts = [raw[k:k+159] for k in range(0,len(raw),159)]
    yield cuts,values,1
    yield [encode(MAX)[:9],b"",encode(MAX)[9:],b""],[MAX],1
    yield [bytes([0,127])+encode(MAX)[:9],b""],[0,127],3
    yield [bytes([42,128]),b"\0"],[42],2
    yield [encode(17),b"\xff"*9,b"\x02"],[17],2
    yield [b""],[],1
    # Duplicating a fragment is valid data. The consumer has no source identity.
    yield [encode(7)],[7],1
    yield [encode(7),encode(7)],[7,7],1


def state(values,status):
    text = b"".join(map(encode,values))
    return struct.pack("<8Q16x",len(values),min(MAX,sum(values)),max(values,default=0),len(text),
                       crc32(text),status,int(sum(values)>MAX),0)


def chain(buf,driver,work,label):
    trace,record,transitions = [],bytearray(),[]
    for i,(parts,values,status) in enumerate(fragments()):
        prev = bytes(80)
        for j,part in enumerate(parts):
            final = int(j==len(parts)-1)
            command = struct.pack("<QQ160s",len(part),final,part)
            record.extend(struct.pack("<Q",int(j==0))+command)
            wire = driver.run(buf,prev+command)
            need(wire==blocks.run(buf,prev+command).encode(),"model transition")
            need(wire[:4]==bytes(4) and wire[12:16]==bytes([80,0,0,0]),"machine status")
            value = int.from_bytes(wire[16:24],"little")
            need(value==(status if final else 0),"stream status")
            prev = wire[32:112]
            if i==1 and j in (0,1):
                need(prev==bytes(56)+struct.pack("<Q16s",9,b"\xff"*9),"carry")
            transitions.append(prev)
            trace.append("EMP6 T "+wire.hex())
        need(prev==state(values,status),"terminal state "+str(i))

    (OUT/"tally.rows").write_bytes(record)
    (OUT/"tally.emp").write_bytes(buf)
    flat = OUT/"compact.bin"
    name = "chain_"+label
    elf = link(name,"pcpos/tally.s",flat)
    need(elf.read_bytes().count(record)==1 and elf.read_bytes().count(buf)==1,"fixtures")
    doc = dict(elf=digest(elf),engine=digest(flat),image=sha256(buf).hexdigest(),
               fragments=sha256(record).hexdigest(),count=len(trace))
    if work:
        doc.update(boot(work.resolve(),elf,label="EMP6 T ",capture=len(trace)))
        need(doc["responses"]==trace,"guest state trace")
        (OUT/(name+".json")).write_bytes((json.dumps(doc,indent=2)+"\n").encode())
    return name,doc,trace,transitions


def adverse(driver,buf,label):
    # Range-valid invented states can have inconsistent histories. Test
    # padding normalization and independent overflow of the byte count.
    suffix=struct.pack("<QQ160s",10,1,encode(MAX))
    for n in (0,1,9):
        s=struct.pack("<8Q16s",1,1,1,1,0,1,0,n,b"x"*16)
        r=driver.run(buf,s+suffix)
        need(r==blocks.run(buf,s+suffix).encode(),"state model")
        need(r[0]==0 and r[32:112]==s[:64+n]+bytes(16-n),"normalize carry padding")
    s=struct.pack("<8Q16x",0,0,0,MAX-8,0,0,0,0)
    r=driver.run(buf,s+suffix)
    need(r==blocks.run(buf,s+suffix).encode(),"overflow model")
    need(r[0]==33 and int.from_bytes(r[4:8],"little")==
         {"tally":1496,"tally_fast":1600}[label] and not any(r[32:]),"total overflow")


def collect(driver,work=None):
    need(digest(D/"vectors.json")==PIN,"stream vectors")
    vectors=json.loads((D/"vectors.json").read_bytes(),object_pairs_hook=unique)
    manifest=json.loads((D/"manifest.json").read_bytes(),object_pairs_hook=unique)
    need(set(vectors)==set(manifest["images"])=={"tally.emp","tally_fast.emp"},"images")
    seen=None
    for key,items in vectors.items():
        buf=(D/key).read_bytes()
        label=Path(key).stem
        need(sha256(buf).hexdigest()==manifest["images"][key]["sha256"],"stream image")
        adverse(driver,buf,label)
        rows,answers=zip(*(expected(it) for it in items))
        need(len(answers)==64,"requests")
        for (d,b),w in zip(rows,answers):
            need(w==driver.run(buf,d,b)==blocks.run(buf,d,b).encode(),"test vector")
        doc=package(buf,pack(rows),label,work)
        if work:
            need(tuple(map(decode,doc["responses"]))==answers,"guest vectors")
        yield "run_"+label,doc,["EMP1 "+w.hex() for w in answers]
        name,doc,trace,states=chain(buf,driver,work,label)
        need(seen is None or states==seen,"state agreement")
        seen=states
        yield name,doc,trace


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--work",type=Path)
    args=p.parse_args()
    for name,doc,trace in collect(Engine(compact=True),args.work):
        print(name,len(trace),doc["elf"][:12],"live" if args.work else "rebuilt",flush=True)
