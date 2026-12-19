"""Replay the inspected Rook 02 disks on disposable media. No deploy or network."""
import argparse
import contextlib
from hashlib import sha256
import json
import os
from pathlib import Path
import queue
import re
import subprocess
import tempfile
import threading
import time
from rook import images, need, OUT

DISKS={
    "norm":"a170295cf9f3ccba36b3bca0ee20dc418fcf98782f8ee20fa671cc4f8aea0d6c",
    "masked":"e3d6524dc4f6d6bed46c8e606a5122cd2c626f78db1fd976d5b124b42b337f8d",
    "dirty":"d21b19576addaf084a88f37b99ab4c59bdc52230db7ca9eb8c65ca9fa6a4cb00"}
HEADER=b"IR JB ER FL MS TX RX HB QM PS"
PAT=re.compile(rb"(?:[A-F0-9]{2} ){10}")
FLAGS=getattr(subprocess,"CREATE_NO_WINDOW",0)


def parse(line):
    need(PAT.fullmatch(line) is not None,"invalid trace row "+repr(line[:80]))
    return bytes.fromhex(line.decode("ascii"))


def rollover(lines):
    need(len(lines)==780,"rollover length")
    tx=xor=hb=0
    for i,line in enumerate(lines):
        j=i%3
        if j==0:
            tx=(tx+1)%256
        elif j==1:
            xor^=tx
        else:
            hb=(hb+1)%256
        want=bytes([j,0,int(j==0),tx if j==0 else 0,tx,xor,hb,0,0])
        need(parse(line)[1:]==want,"rollover row "+str(i))


@contextlib.contextmanager
def vm(cfg,tag,data,board="pc"):
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        path=Path(tmp)
        (path/"boot.img").write_bytes(data)
        args=[cfg.qemu,"-L",cfg.fw,"-machine",board+",accel=tcg","-cpu","qemu64",
              "-m","16M","-smp","1","-nic","none","-no-user-config","-monitor","none",
              "-no-reboot","-no-shutdown","-drive","file=boot.img,format=raw,if=ide,snapshot=on"]
        if tag=="small":
            args+=["-nographic"]
        else:
            args+=["-display","none","-serial","stdio"]
        if tag=="wrap":
            args+=["-icount","shift=4,sleep=off"]
        q=queue.Queue()
        with (OUT/("rook-"+tag+".err")).open("wb") as err, subprocess.Popen(
                args,cwd=path,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=err,
                creationflags=FLAGS) as p:
            def collect():
                for line in p.stdout:
                    q.put(line.rstrip(b"\r\n"))
                q.put(None)
            thread=threading.Thread(target=collect,daemon=True)
            thread.start()
            trace=[]
            def read(limit=5):
                line=q.get(timeout=limit)
                need(line is not None,"early exit "+tag)
                trace.append(line)
                return line
            def key(x):
                p.stdin.write(x)
                p.stdin.flush()
            try:
                if tag!="small":
                    banner=[read(10) for _ in range(4)]
                    need(b"ROOK 02" in banner[0] and banner[-1]==HEADER,"header")
                yield read,key
            finally:
                if p.poll() is None:
                    p.terminate()
                p.wait(timeout=5)
                thread.join(timeout=3)
                (OUT/("rook-"+tag+".txt")).write_bytes(b"\n".join(trace)+b"\n")


def normal(cfg,board,disk,label=None):
    data=disk if board=="pc" else disk.ljust(1048576,b"\0")
    with vm(cfg,label or board,data,board) as (read,key):
        before=[parse(read()) for _ in range(6)]
        need([r[1] for r in before]==[0,1,2]*2 and before[-1][3:8]==bytes([0,0,2,3,2]),"initial")
        def see(cmd,pred):
            key(cmd)
            rows=[]
            for _ in range(30):
                r=parse(read())
                rows.append(r)
                if pred(r):return rows
            raise ValueError("command did not settle",cmd)
        a=see(b"f",lambda r:r[2]!=0)
        bad=a[-1]
        need(bad[1:3]==bytes([0,32]) and bad[3:8]==(before+a)[-2][3:8],"failed producer")
        after=[parse(read()) for _ in range(8)]
        need(all(r[8]==1 and r[1] in (2,3) and r[3:7]==bad[3:7] for r in after)
             and (after[-1][7]-bad[7])%256>=2,"isolation")
        pause=see(b"p",lambda r:r[9]==1)[-1]
        need(all(parse(read())[1:]==pause[1:] for _ in range(3)),"pause")
        see(b"p",lambda r:r[9]==0)
        see(b"r",lambda r:r[8]==0 and r[1]==0 and r[3]==1)
        got=see(b"",lambda r:r[1]==1 and r[3]==0)[-1]
        need(got[5]==(bad[5]+1)%256 and got[6]==bad[6]^got[5],"recovery")
        see(b"h",lambda r:r[1]==4)
        need(read()==b"HALTED","termination")
    print(label or board,len(data),"fault and recovery, serial controls",flush=True)


def altered(cfg,disk):
    policy=images()[0]
    need(disk.count(policy)==1,"source match")
    def change(pos,value):
        buf=bytearray(policy)
        buf[pos]=value
        return disk.replace(policy,bytes(buf))

    with vm(cfg,"invalid",change(16,255)) as (read,_):
        need(read()==b"POLICY STOP 09 ","invalid")
    count=bytes.fromhex("010a000003000000")
    need(policy.count(count)==1,"scan")
    with vm(cfg,"idle",change(policy.index(count)+4,0)) as (read,_):
        need(all(parse(read())[1:]==bytes([3])+bytes(8) for _ in range(12)),"idle")
    for reg,n,label in [(7,0,"empty"),(8,1,"full")]:
        with vm(cfg,label,change(-7,reg)) as (read,_):
            if n:
                need(parse(read())[1:]==bytes([0,0,1,1,1,0,0,0,0]),"first entry")
            need(read()==f"CONTRACT STOP entries {n:02X} ".encode(),"admission")
    with vm(cfg,"mask",change(-15,8)) as (read,key):
        for _ in range(3):
            parse(read())
        key(b"f")
        for n in range(4,34):
            if parse(read())[1:3]==bytes([0,32]):
                break
        else:
            raise ValueError("failure absent")
        need(read()==f"CONTRACT STOP entries {n:02X} ".encode(),"mask")
    # Make a valid policy that always chooses the beacon and resets its
    # cooldown to zero. The next tick still satisfies the actual guard.
    modified=bytearray(policy)
    for i,old,new in [(34,bytes.fromhex("0109000003000000"),2),
                      (102,bytes.fromhex("0102000003000000"),0)]:
        pos=16+8*i
        need(modified[pos:pos+8]==old,"control position")
        modified[pos+4]=new
    with vm(cfg,"beacon",disk.replace(policy,bytes(modified))) as (read,_):
        for i in range(1,13):
            need(parse(read())[1:]==bytes([2,0,0,0,0,0,i,0,0]),"beacon")
    print("invalid, idle, empty, full, mask, repeated beacon",flush=True)


def main():
    p=argparse.ArgumentParser()
    for arg in ("qemu","fw","disks"):
        p.add_argument("--"+arg,required=True,type=Path)
    p.add_argument("--variants",action="store_true")
    cfg=p.parse_args()
    cfg.fw=cfg.fw.resolve()
    cfg.qemu=cfg.qemu.resolve()
    data={}
    for k,h in DISKS.items():
        data[k]=(cfg.disks/(k+".img")).read_bytes()
        need(sha256(data[k]).hexdigest()==h,"disk "+k)
    disk=data["norm"]
    OUT.mkdir(exist_ok=True)
    for board in ("pc","q35"):
        normal(cfg,board,disk)
    with vm(cfg,"small",disk,"q35") as (read,_):
        for _ in range(40):
            line=read()
            if b"could not read the boot disk" in line or b"ROOK 02" in line:
                print("small Q35",line[:128],flush=True)
                break
        else:
            raise ValueError("inconclusive small Q35")
    with vm(cfg,"wrap",disk) as (read,_):
        lines=[read() for _ in range(780)]
        rollover(lines)
        for bad in (lines[:-1],lines[:-1]+[lines[-1][:-1]]):
            try:
                rollover(bad)
            except RuntimeError:
                continue
            raise RuntimeError("invalid trace accepted")
    print("780 rows, two broken traces rejected",flush=True)
    with vm(cfg,"masked",data["masked"]) as (read,_):
        start=time.monotonic()
        try:
            read(0.7)
        except queue.Empty:
            need(time.monotonic()-start>=0.65,"short observation")
        else:
            raise ValueError("unexpected event")
    with vm(cfg,"dirty",data["dirty"]) as (read,key):
        for _ in range(3):
            parse(read())
        key(b"f")
        for _ in range(30):
            line=read()
            if line==b"LEAK STOP 20 ":
                break
            need(parse(line)[2]==0,"dirty")
        else:
            raise ValueError("dirty control absent")
    print("masked, synthetic dirty",flush=True)
    altered(cfg,disk)
    if cfg.variants:
        for name,h in [
            ("pool","72189e82f9c60124f589f38fc5f8ce74fd0bf960ac677eb5cf6d4a8da8c97345"),
            ("select","e0b715c6400934a31715e51e718badc6d92eff117f53d00bc98cbbe8f959d63f"),
            ("shift","96814399402bd17a5f9755746aaf6ca3d5616ca3ca4ed3d55df742c07dc1c488")]:
            b=(cfg.disks/(name+".img")).read_bytes()
            need(sha256(b).hexdigest()==h,"variant "+name)
            normal(cfg,"pc",b,name)


if __name__=="__main__":
    main()
