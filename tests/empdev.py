"""Windows x64. Run in a private directory with no other tools copied there."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from control import cell, image
from develop import ANSWER, D, ROOT, need, program
from receipt4 import unique


def check(tmp):
    exe=tmp/"empdev.exe"
    shutil.copyfile(ROOT/"out"/exe.name,exe)
    need(exe.read_bytes().count((ROOT/"out/compact.bin").read_bytes())==1,"engine")
    total=0
    def invoke(*args):
        return subprocess.run([exe,*args],cwd=tmp,capture_output=True,timeout=10,
                              stdin=subprocess.DEVNULL)
    def call(rc,*args):
        nonlocal total
        p=invoke(*args)
        total+=1
        need(p.returncode==rc,(rc,args,p.returncode,p.stderr,p.stdout[:128]))
        if rc==2:
            need(p.stderr.startswith((b"empdev:",b"Emperor")) and not p.stdout,"adapter error")
            return
        need(not p.stderr,"spurious error")
        if args==("--help",):
            need(b"Emperor" in p.stdout,"usage")
            return
        answer=json.loads(p.stdout,object_pairs_hook=unique)
        need(bool(rc)==bool(answer["status"]),"engine response",args)
        return answer
    def put(name,data):
        (tmp/name).write_bytes(data)
        return name

    tool=put("a file \u03b1.emp",program("rewrite"))
    inspector=put("stat.emp",program("census"))
    maker=put("build.emp",(D.parent/"construct/adder.emp").read_bytes())
    checker=put("accept.emp",(D.parent/"construct/accept.emp").read_bytes())
    src=put("source.emp",ANSWER)
    edit="000000000d000000010000002a000000"
    data=put("data.bin",b"\0\n\r\x1a\xff")
    call(0,"--help")
    for args in [[],["file"],["file",tool],["file",tool,data,"-"],["other",tool,data,"-","-"],
                 ["file",tool,data,"-","-","1","0"],["file",tool,data,"-","-","4294967296"],
                 ["file","absent",data,"-","-"],["file",tool,"absent","-","-"],
                 ["subject",tool,"-","-","-"],["file",tool,data,"00"*252,"-"]]:
        call(2,*args)
    for s in ("","w0","0","-1"," ","00"*257,"1\u044f"):
        call(2,"file",tool,data,s,"-")
    for name in ("","D:bad.emp","a:b.emp","/dir/old.emp","sub/old.emp","..\\other.emp",
                 ".emp","bad.emp.","a b.emp","aux.emp","nul.emp","lpt1.emp","prn.emp",
                 "com0.emp","con.emp","COM1.emp","foo.exe","a"*65+".emp","a.emp:other"):
        call(2,"file",maker,"-","0500000000000000",name)
    for bad in (b"",bytes(23),ANSWER[:-1],ANSWER+b"\0",bytes(257),ANSWER[:24]+b"\xff"+bytes(7)):
        call(2,"subject",inspector,put("bad",bad),"-","-")
    for suffix in ("-", "00", "000102", "0001020304"):
        call(2,"text",inspector,put("sample.txt",b"x"),suffix,"-")
    for bad in (b"",b"x\0",b"a\0b",b"\x80",bytes(257),b"x"*253):
        call(2,"text",inspector,put("bad",bad),"01000000","-")
    for bad in (bytes(257),bytes(258),bytes(4096)):
        call(2,"file",inspector,put("bad",bad),"-","-")
    call(2,"file",put("long",bytes(8209)),"-","-","-")
    need(call(1,"file",tool,data,"-","-")["status"]==12,"no auto-padding")
    need(call(1,"file",put("edge",bytes(8208)),"-","-","-")["status"]==2,"max image")
    need(call(0,"subject",inspector,src,"-","-")["value"]=="258","census")
    need(call(1,"subject",tool,src,edit,"missing.emp","72")["status"]==32,"late budget")
    need(not (tmp/"missing.emp").exists(),"published failure")
    need(call(1,"subject",tool,src,edit[:-2]+"01","missing.emp")["status"]==37,"guard")
    need(not (tmp/"missing.emp").exists(),"published stale rewrite")
    new="thirteen.emp"
    need(call(0,"subject",tool,src,edit,new,"73")["value"]=="32","edited extent")
    want=ANSWER[:20]+b"\r"+ANSWER[21:]
    need((tmp/new).read_bytes()==want and call(0,"file",new,"-","-","-")["value"]=="13","edit")
    call(2,"subject",tool,src,edit,src)
    need((tmp/src).read_bytes()==ANSWER,"source replaced")
    five="0500000000000000"
    call(0,"file",maker,"-",five,"five.emp")
    need(call(0,"subject",checker,"five.emp",five,"-")["value"]=="1","good")
    need(call(0,"subject",checker,"five.emp","0000000000000000","-")["value"]=="0","mismatch")
    need(call(0,"file","five.emp","-",five,"-")["value"]=="10","use")
    call(2,"subject",checker,"five.emp",five+"00","-")
    name="a"*64+".emp"
    call(0,"file",maker,data,"010203",name)
    need(call(0,"subject",checker,name,"000a0d1aff010203","-")["value"]=="1","binary file")
    first=put("first.emp",image(cell(5,1),cell(0,1),size=256))
    for buf in (b"x",b"x\r\n",b"A"*252):
        r=call(0,"text",first,put("source.txt",buf),"12345678","-")
        need(int(r["value"])==int.from_bytes(buf[:8],"little"),"source bytes")
    last=put("last.emp",image(cell(1,2,k=248),cell(5,1,2),cell(0,1),size=256))
    for buf in (b"z",b"abcd"*63):
        r=call(0,"text",last,put("source.txt",buf),"12345678","-")
        need(int(r["value"])==int.from_bytes(buf.ljust(252,b"\0")[248:]+bytes.fromhex("12345678"),
                                            "little"),"tail")
    # A tool can lie about the result. Copy 40 payload bytes, return its
    # untrusted extent from input position 40. This is a test fixture only.
    ops=[]
    for i in range(0,40,8):
        ops.extend([cell(1,1,k=i),cell(5,2,1),cell(0x45,2,1)])
    copier=put("copy.emp",image(*ops,cell(1,1,k=40),cell(5,2,1),cell(0,2),size=48,output=40))
    for length,blob in [(0,ANSWER),(23,ANSWER),(24,ANSWER),(33,ANSWER),(41,ANSWER),
                        (32,ANSWER+b"\1"),(32,ANSWER[:-8]+bytes([9])+bytes(7)),
                        (32,bytes(32)),(2**32+32,ANSWER),(2**64-1,ANSWER)]:
        raw=blob.ljust(40,b"\0")+length.to_bytes(8,"little")
        call(2,"file",copier,"-",raw.hex(),"refuse.emp")
        need(not (tmp/"refuse.emp").exists(),"bad publication")
    trap=image(cell(0x23,0),cell(0))
    raw=trap.ljust(40,b"\0")+len(trap).to_bytes(8,"little")
    call(0,"file",copier,"-",raw.hex(),"trap.emp")
    need(call(1,"file","trap.emp","-","-","-")["status"]==37,"preflight must not execute")
    # Two independent processes, one name. Either can win, never both.
    def compete(k):
        p=invoke("file",maker,"-",k,"race.emp")
        return p.returncode,k
    with ThreadPoolExecutor(max_workers=2) as pool:
        pair=sorted(pool.map(compete,[five,"0102030405060708"]))
    need([x for x,_ in pair]==[0,2],"name contention",pair)
    need(call(0,"subject",checker,"race.emp",pair[0][1],"-")["value"]=="1","wrong winner")
    return total+2


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as d:
        print(check(Path(d)),"adapter processes")
