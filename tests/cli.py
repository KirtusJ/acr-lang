"""Black-box runner checks. Copy only the executable and test inputs out of tree."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile

from control import trials, image, cell, blocks, CAP, MAX
from direct_guest import batch, CASES
from stream import unpack
from receipt4 import unique

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out"


def need(ok, *detail):
    if not ok:
        raise ValueError("CLI mismatch", *detail)


def check(tmp, exe):
    runner = tmp / exe.name
    shutil.copy2(exe,runner)
    total = 0
    def cmd(expected,*args):
        nonlocal total
        proc = subprocess.run([str(runner),*args],cwd=tmp,capture_output=True,timeout=8,
                              stdin=subprocess.DEVNULL)
        need(proc.returncode==expected,args,proc.returncode,proc.stderr)
        need((expected==2)==bool(proc.stderr),args)
        if expected==2:
            need(not proc.stdout,"unexpected answer")
        total += 1
        return proc.stdout

    need(b"Emperor" in cmd(0,"--help"))
    for args in [[],["--raw"],["--help","extra"],["absent.emp"],["file.emp","1","2","3"]]:
        cmd(2,*args)
    name = "test 42 \u03b1.emp"
    prog = tmp/name
    prog.write_bytes((ROOT/"examples/answer.emp").read_bytes())
    for s in ["0","gg","-0","++","1 "," 1","0x","0a\t1","ff"*257,"\u0130A","\u04011"]:
        cmd(2,name,s)
    for b in ["4294967296","9999999999","00000000000","-1","A","3 ","+"] :
        cmd(2,name,"-",b)
    need(json.loads(cmd(0,name))["value"]=="42")
    need(cmd(0,"--raw",name)==cmd(0,"--raw",name,"-","0000000002"))
    need(json.loads(cmd(1,name,"-","4294967295"))["status"]==13)
    prog.rename(tmp/"test.acr")
    cmd(2,name)
    need(json.loads(cmd(0,"test.acr"))["value"]=="42")
    def probe(code,data,budget,want,validate_json=True):
        prog.write_bytes(code)
        fields = [name,data.hex().upper() or "-",str(budget)]
        status,offset,steps,size,val,bound = struct.unpack_from("<IIIIQI",want)
        rc = int(status!=0)
        need(cmd(rc,"--raw",*fields) == want,fields)
        if validate_json:
            data = json.loads(cmd(rc,*fields),object_pairs_hook=unique)
            need(data == dict(status=status,offset=offset,steps=steps,size=size,value=str(val),
                              bound=bound,output=want[32:32+size].hex()),data)
            need(all(type(data[k]) is int for k in ("status","offset","steps","size","bound")))
    for key in CASES:
        code,stream,wants = batch(key)
        for (data,n),want in zip(unpack(stream),wants,strict=True):
            probe(code,data,n,want)
    for _,code,data,n,want in trials():
        if len(data)<=256:
            probe(code,data,n,want)
    for code in (b"", bytes(16),bytes(8208),bytes(8209),bytes(32768)):
        probe(code,b"",CAP,blocks.run(code).encode())
    code = image(cell(5,1),cell(0x45,1),cell(0,1),size=256,output=256)
    inp = MAX.to_bytes(8,"little")+bytes(range(248))
    probe(code,inp,CAP,blocks.run(code,inp).encode())
    return total


if __name__ == "__main__":
    exe=OUT/("emperor.exe" if os.name=="nt" else "emperor")
    blob=exe.read_bytes()
    need(blob.count((OUT/"compact.bin").read_bytes())==1)
    with tempfile.TemporaryDirectory() as t:
        n = check(Path(t),exe)
    print(json.dumps(dict(bytes=len(blob),sha256=hashlib.sha256(blob).hexdigest(),invocations=n)))
