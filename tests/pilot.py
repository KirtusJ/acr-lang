"""Native and PCP-OS checks of the experimental L0 library. No generator import."""
import argparse
import json
from hashlib import sha256
from pathlib import Path
import struct
import sys
from zlib import crc32

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from guest import need, OUT, boot, link, digest
from stream import pack, package, decode
from native import Engine
from receipt4 import unique
import blocks

LIB = ROOT/"library"
CAP = 1<<20
VECTORS = "5ea692aff7cb70c19444c9f2a44bb0a22c2a1d740277fac631242d5c2897ed1a"


def oversized(label,buf,e,work):
    # Stream transport declines a 257-byte item. Exercise the raw ABI separately.
    data = bytes(range(256))
    try:
        pack([(data+b"x",CAP)])
    except RuntimeError as err:
        need(str(err)=="input","unexpected transport error")
    else:
        raise ValueError("transport accepted 257")
    response = struct.pack("<II280x",12,10)
    need(e.run(buf,data,CAP,sizes=(len(buf),257))==response,"native length")
    flat = OUT/"compact.bin"
    fixture = struct.pack("<II",CAP,0)+data
    (OUT/"length257.data").write_bytes(fixture)
    (OUT/"length257.emp").write_bytes(buf)
    elf = link("length257_"+label,"pcpos/oversize.s",flat)
    need(elf.read_bytes().count(fixture+b"\xa5"*256+buf)==1,"fixture bytes")
    result = dict(elf=digest(elf),engine=digest(flat),image=sha256(buf).hexdigest(),
                  fixture=sha256(fixture).hexdigest(),declared=257)
    if work:
        result.update(boot(work.resolve(),elf,label="EMP1 ",capture=1))
        need(decode(result["responses"][0])==response,"oversize result")
        (OUT/(elf.stem+".json")).write_bytes((json.dumps(result,indent=2)+"\n").encode())
    return elf.stem,result,[response]


def boundaries():
    # A legal empty frame can be a prefix of a one-bit modification of a
    # longer one. This exercises recognition of a prefix in stream context.
    def frame(head):
        return head + crc32(head).to_bytes(4,"little")
    empty = frame(bytes(1))
    a = frame(b"\x04"+empty[1:])
    changed = empty+a[5:]
    need(a[1:]==changed[1:] and a[0]^changed[0]==4,"one changed bit")
    long = frame(b"\xf8\x01"+bytes(range(248)))
    # fill, physical window, status, bytes consumed, length, payload, steps
    def test(n,window,status,used,length,payload,steps):
        need(n<=len(window)<=254 and (status==0 or used<=n),"window")
        command = struct.pack("<H254s",n,window)
        value = status | used<<16 | length<<32
        reply = struct.pack("<4IQII256s",0,0xffffffff,steps,248,value,14733,0,payload)
        return (command,CAP),reply
    yield test(9,a,1,9,4,empty[1:],443)
    yield test(9,changed,1,5,0,b"",239)
    yield test(4,changed,0,0,5,b"",144)
    yield test(5,changed,1,5,0,b"",219)
    yield test(254,empty+long[:249],1,5,0,b"",1464)
    yield test(249,long,0,0,254,b"",1388)
    yield test(249,long[:249]+b"abcde",0,0,254,b"",1388)
    yield test(254,long,1,254,248,bytes(range(248)),14177)


def nesting(folder,engine):
    manifest=json.loads((folder/"manifest.json").read_bytes())
    for name,info in manifest["leaves"].items():
        raw=(folder/info["harness"]).read_bytes()
        at=info["at"]
        cells=raw[at:at+8*info["cells"]]
        need(sha256(cells).hexdigest()==info["sha256"],"leaf identity")
        for extra in (0,1):
            n=16-info["depth"]+extra
            code=(bytes.fromhex("20 07 00 00 00 00 00 00")
                  +bytes.fromhex("30 07 00 00 00 00 00 00")*n
                  +cells
                  +bytes.fromhex("32 00 00 00 00 00 00 00")*n+bytes(8))
            img=bytes.fromhex("a743521a01010000")+struct.pack("<4H",len(code)//8,0,0,0)+code
            ans=engine.run(img)
            need(blocks.run(img).encode()==ans,"nesting model")
            need(ans[0]==(14 if extra else 0),"nesting verdict "+name)
            if not extra:
                need(int.from_bytes(ans[24:28],"little")==2+2*n+info["cost"],"cost")
            yield name,n,ans


def expected(item):
    data = bytes.fromhex(item["input"])
    r = item["result"]
    out = bytes.fromhex(r["output"])
    need(len(data)<=256 and len(out)==r["size"]<=256,"size")
    reply = struct.pack("<4IQII256s",r["status"],r["offset"],r["steps"],len(out),
                        int(r["value"]),r["bound"],0,out)
    return (data,item["budget"]),reply


def collect(e, work=None):
    manifest = json.loads((LIB/"manifest.json").read_bytes(),object_pairs_hook=unique)
    need(digest(LIB/"vectors.json")==VECTORS,"vector identity")
    vs = json.loads((LIB/"vectors.json").read_bytes(),object_pairs_hook=unique)
    need(set(vs)==set(manifest["images"]) and len(vs)==12,"image set")
    for key,items in vs.items():
        p = (LIB/key).resolve()
        need(p.is_relative_to(LIB.resolve()) and p.suffix==".emp","program path")
        buf = p.read_bytes()
        need(digest(p)==manifest["images"][key]["sha256"],"image pin")
        need(len(items)==64,"rows")
        label = "std_"+p.parent.name+"_"+p.stem
        batches = [(label,[expected(item) for item in items])]
        if key=="lib/frame_dec.emp":
            batches.append(("std_windows",list(boundaries())))
        for name,data in batches:
            rows,answers = zip(*data)
            for (inp,b),want in data:
                need(e.run(buf,inp,b)==want==blocks.run(buf,inp,b).encode(),"library "+name)
            result = package(buf,pack(rows),name,work)
            if work:
                need([decode(x) for x in result["responses"]]==list(answers),"guest vs library")
            yield "run_"+name,result,list(answers)
        if key in ("lib/crc32.emp","lib/frame_dec.emp"):
            yield oversized(p.stem,buf,e,work)


if __name__=="__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--work",type=Path)
    opt = ap.parse_args()
    driver = Engine(compact=True)
    depths = list(nesting(LIB,driver))
    need(len(depths)==16,"8 leaves")
    print("depth checks",len(depths),flush=True)
    for name,doc,answers in collect(driver,opt.work):
        print(name,len(answers),doc["elf"][:12],"guest" if opt.work else "rebuilt",flush=True)
