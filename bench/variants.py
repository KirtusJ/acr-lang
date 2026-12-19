"""Assembly comparisons against the compact engine. Windows x64 driver and optional PCP-OS replay."""
import argparse
import ctypes as ct
import json
import os
from pathlib import Path
import random
import sys
from time import perf_counter_ns

from paired import Engine, need, adapter, OUT, call, assembly, blocks, vectors, digest, ROOT
from control import image, cell, cond, ret, end, repeat, done, trials, CAP
import cases
import guest

PIN = "68b252b064fce6749e4d3a0c369eec06bd70ad89772eb7329e907f6a269f1d90"
PADS = (0,16,32,48)
OFFS = (0,16,32,48,4080)
NAMES = ("base","defer","memory","tree","combined","split","bounded","tail","short")
TESTS = ("costbug","tailbug")
# The direct branch destinations retain their original assembly bodies.
OPS = {
    0: ".return .const .put .high .get8 .get64",
    16: ".plus .minus .product .divide .remainder .and .or .xor .left .right",
    32: ".eq .lt .select .require",
    48: ".Lif .Ljump .Lend .Lrepeat",
    64: " ".join([".Lmemory"]*6)
}


def once(s, old, new):
    need(s.count(old)==1, "unanticipated source")
    return s.replace(old, new)


def dispatch():
    # Split at nibble boundaries. Each leaf handles holes explicitly.
    lines = ["    cmp r11d, 0x20", "    jae .Lupper", "    cmp r11d, 0x10",
             "    jae .Lgroup16"]
    for n, targets in OPS.items():
        if n == 32:
            lines += [".Lupper:", "    cmp r11d, 0x30", "    jb .Lgroup32",
                      "    cmp r11d, 0x40", "    jae .Lgroup64", "    jmp .Lgroup48"]
        lines.append(f".Lgroup{n}:")
        if n == 64:
            lines += ["    cmp r11d, 0x45", "    jbe .Lmemory"]
        else:
            for k, target in enumerate(targets.split(),n):
                lines += [f"    cmp r11d, {k}", f"    je {target}"]
        lines.append("    jmp .inconsistent")
    return "\n".join(lines)+"\n"


def generate(name):
    need(name in NAMES+TESTS, "unknown variant")
    s = (ROOT/"engine/run.s").read_text(encoding="utf8")
    check = (ROOT/"engine/check.inc").read_text(encoding="utf8")
    if name in ("memory","combined","split","bounded","costbug"):
        fast = ".advance" if name=="costbug" else ".Lunit"
        check = once(check, "    cmp ecx, 0x30\n    jae .block",
                     f"    cmp ecx, 0x30\n    jb .Lunit\n    cmp ecx, 0x40\n"
                     f"    jae {fast}\n    jmp .block\n.Lunit:")
    if name in ("tree","combined","split","bounded"):
        begin = s.index(".ifdef EMP_TREE\n")
        finish = s.index(".const:\n",begin)
        s = s[:begin]+dispatch()+s[finish:]
    if name in ("defer","combined","split","bounded"):
        start = s.index("    lea rdi, [rbx + 10240]")
        stop = s.index("    # Before reading",start)
        clear = s[start:stop]
        s = s[:start]+s[stop:]
        if name in ("split","bounded"):
            # All counters through offset 703 are initialized. In bounded
            # only, targets must be assigned on every path before use.
            n = 384 if name=="split" else 88
            clear = (f"    lea rdi, [rbx + 10240]\n    mov ecx, {n}\n    rep stosq\n")
            mark = "    # Execution."
            s = once(s,mark,"    xor eax, eax\n    lea rdi, [rbx + 13312]\n"
                     "    mov ecx, 288\n    rep stosq\n"+mark)
        mark = "    # Preflight."
        s = once(s,mark,"    xor eax, eax\n"+clear+mark)
    if name in ("tail","short","tailbug"):
        # Use the exact same instruction layout. Vary only the first ECX.
        count = {"tail":704, "short":672, "tailbug":671}[name]
        s = once(s,"    mov ecx, 768\n.endif",f"    mov ecx, {count}\n.endif")
    return ".set PROFILE1, 1\n.set PREDICATES, 1\n"+once(s,'.include "engine/check.inc"',check)


def compile_all():
    need(os.name=="nt" and digest(OUT/"compact.bin")==PIN, "run python -O tools/build.py on Windows with the specified LLVM toolchain")
    blobs = {}
    for name in NAMES+TESTS:
        stem = OUT/("var_"+name)
        stem.with_suffix(".s").write_text(generate(name),encoding="utf8",newline="\n")
        assembly(stem.with_suffix(".s"),"x86_64-unknown-none-elf",stem.with_suffix(".o"))
        call(os.getenv("LLD","lld"),"-flavor","gnu","-m","elf_x86_64","-Ttext=0",
             "--oformat=binary","--entry=emp_run","-o",stem.with_suffix(".bin"),stem.with_suffix(".o"))
        blobs[name] = stem.with_suffix(".bin").read_bytes()
        need(0<len(blobs[name])<4000, name)
    need(blobs["base"]==(OUT/"compact.bin").read_bytes(),"reference bytes")
    for n in ("tail","short","tailbug"):
        need(blobs[n]==blobs["base"].replace(b"\xb9\x00\x03\x00\x00",
             b"\xb9"+{"tail":704,"short":672,"tailbug":671}[n].to_bytes(4,"little"),1), "layout")
    return blobs


def link(blobs):
    layout = [".text"]
    symbols = {}
    for slot in range(2):
        for pad in PADS:
            for name in (blobs if slot==0 else reversed(blobs)):
                sym = f"v_{name}_{slot}_{pad}"
                symbols[sym] = (name,slot,pad)
                layout.extend([".balign 4096",f".space {pad}, 0x90",".globl "+sym,
                               sym+":",f'.incbin "out/var_{name}.bin"'])
    (OUT/"variants.s").write_text("\n".join(layout)+"\n",encoding="ascii",newline="\n")
    assembly("out/variants.s","x86_64-pc-windows-msvc",OUT/"variants.obj")
    lib = OUT/"variants.dll"
    call(os.getenv("LLD","lld"),"-flavor","link","/dll","/noentry","/nodefaultlib",
         "/timestamp:0","/out:"+str(lib),OUT/"variants.obj",*("/export:"+s for s in symbols))
    dll = ct.CDLL(str(lib))
    entries = {}
    for sym,key in symbols.items():
        n,slot,pad = key
        p = ct.cast(getattr(dll,sym),ct.c_void_p).value
        need(p%4096==pad and ct.string_at(p,len(blobs[n]))==blobs[n],sym)
        entries[key] = p
    need(len(set(entries.values()))==len(entries), "distinct entries")
    return dll,entries


def workloads(pr):
    for tag,i,d in vectors():
        if tag in ("p1_1024","gcd64","sort16","ordered","early_reject","late_reject","p0_64"):
            yield tag,i,d
    yield "bad_magic",bytes(24),b""
    yield "return",image(ret),b""
    yield "const",image(*([cell(1,k=7)]*1023),ret),b""
    mem = [cell(op,2) for op in range(64,70)]*170
    yield "memory",image(*mem,ret,output=8),b""
    yield "skipped",image(cond,*mem,end,ret,output=8),b""
    yield "loop",image(cell(1,1,k=500),repeat(500,1),cell(0x21,0,0,1),
                       cell(0x22,2,1),done,cell(0,2)),b""
    data = bytes([1,0,1,0,0,0,0])
    yield "shift",(ROOT/"examples/schedule/shift.emp").read_bytes(),data
    if pr:
        import rook
        import arcade
        yield "rook",rook.images()[0],data
        yield "grid",arcade.load("raster"),bytes([224,*arcade.PATH])


def extra(work):
    def row(tag,i,d=b"",b=CAP):
        return tag,i,d,b,blocks.run(i,d,b).encode()
    for tag,i,d in work:
        yield row(tag,i,d)
    yield row("alias",image(cell(1,1,k=2),cell(0x10,1,1,1),cell(0,1)))
    yield row("scratch tail",image(cell(1,2,k=2040),cell(65,3,2),cell(0,3)))
    yield row("stage",image(ret,output=256))
    yield row("P0stage",cases.image(ret))
    yield row("end target",image(*([cell(1)]*1020),cond,cell(1),end,ret))
    yield row("no budget",image(ret),b"",0)
    yield row("input first",image(ret,size=1),b"",CAP+1)
    yield row("bad budget",image(ret),b"",CAP+1)
    for op in range(64,70):
        for cap,z,fuel,code,offset,w in [(CAP-1,0,CAP,15,32,0),
                                          (CAP-1,1,CAP,11,35,0),
                                          (CAP-3,0,0,32,16,CAP)]:
            item = row("W",image(repeat(cap),done,cell(op,0,0,z),ret),b"",fuel)
            want = item[-1]
            need((want[0],int.from_bytes(want[4:8],"little"),
                  int.from_bytes(want[24:28],"little"))==(code,offset,w),"W prediction")
            yield item
        item = row("skipped W",image(cond,repeat(CAP//2),cell(op),done,end,ret))
        need(item[-1][0]==15 and item[-1][4]==40,"skipped cost")
        yield item
    for op in range(256):
        for mk in (cases.image,image):
            yield row("code",mk(cell(op),ret))
    for x in range(16):
        yield row("loop depth",image(cell(1,1,k=2),*([repeat(2,1)] + [cond]*x),
                                     *([end]*x),done,ret))


def validate(blobs,work):
    import isa_check
    from apps import guest_cases
    added = list(extra(work))
    rows = list(trials())+list(guest_cases())+added
    for title,i,d,b,w in cases.cases():
        # Some Profile 0 tests specifically require Profile 1 to be unavailable.
        if len(i)>5 and i[5]==1:
            w = blocks.run(i,d,b).encode()
        rows.append((title,i,d,b,w))
    results = {}
    for n,blob in blobs.items():
        if n in TESTS:
            try:
                isa_check.exercise(True,True,candidate=blob,more=added)
            except ValueError as exc:
                msg=str(exc)
                need(("'uninitialized private read', 5368, 8" in msg if n=="tailbug" else
                      len(exc.args)==4 and exc.args[0]=="scratch zeroed" and
                      exc.args[2][-8:]=="05000000" and exc.args[3][-8:]=="06000000"), "unexpected control "+msg)
                results[n] = msg
            else:
                raise ValueError("undetected "+n)
            continue
        results[n] = isa_check.exercise(True,True,candidate=blob,more=added)
    dll,table = link({k:blobs[k] for k in NAMES})
    driver = Engine(compact=True)
    for n in NAMES:
        driver.entry = ct.CFUNCTYPE(None,ct.c_void_p)(table[n,0,0])
        for m, (title,i,d,b,w) in enumerate(rows):
            got = driver.run(i,d,b,fill=(0x10,0xa5,0xff,1)[m%4])
            need(got==w, f"{n} {m} {title} {got[:28].hex()} {w[:28].hex()}")
    print("native",len(rows),"per variant",flush=True)
    return dict(bounded=results,native=len(rows)),dll,table


def boot_all(work,lab):
    # No changes to the shipping sources or engines.
    n = guest.fixtures(True,list(extra(work)))
    for name in NAMES:
        label = "V"+name+" PAIRS"
        src = (ROOT/"pcpos/check.s").read_text(encoding="utf8")
        base = "var_"+name
        src = once(src,"out/compact.bin",f"out/{base}.bin")
        src = once(src,"AL3 GCD8 SORTBITS PAIRS",label)
        path = OUT/(base+"_check.s")
        path.write_text(".set EXTENDED,1\n.set COMPACT,1\n"+src,encoding="utf8",newline="\n")
        flat = OUT/(base+".bin")
        elf = guest.link(base+"_check",path,flat)
        results = dict(elf=digest(elf),cases=n,suite=digest(OUT/"suite1.bin"),engine=digest(flat))
        results.update(guest.boot(lab.resolve(),elf,label=label))
        (OUT/(base+"_guest.json")).write_text(json.dumps(results,indent=2)+"\n",
                                               encoding="ascii",newline="\n")
        print(name,n,"guest cases and sweeps",flush=True)

def measure(work,table,seed,rounds):
    import platform
    from statistics import median
    rng = random.Random(seed)
    batch = adapter()
    arena = ct.create_string_buffer(28672)
    base = (ct.addressof(arena)+4095+64)&-4096
    driver = Engine(compact=True)
    rows = {}
    for tag,i,d in work:
        w = blocks.run(i,d)
        calls = 64 if len(i)>3000 or w.spent>900 else (1024 if len(i)>200 else 2048)
        expected = w.encode()
        samples = []

        def timer(ptr,code):
            driver.address = ptr
            need(driver.run(i,d)==expected,"restore request")
            need(batch(ptr,code,3)==3*w.spent,"warm")
            a = perf_counter_ns()
            total = batch(ptr,code,calls)
            duration = perf_counter_ns()-a
            need(total==w.spent*calls and duration>0,"steps")
            need(ct.string_at(ptr,288)==expected,"result")
            need(ct.string_at(ptr+10240,6144)==bytes(6144),"workspace")
            return duration

        for _ in range(rounds):
            pairs = [(v,pad,off,slot) for v in (*NAMES,"same","offset")
                     for pad in PADS for off in OFFS for slot in (0,1)]
            rng.shuffle(pairs)
            for v,pad,off,slot in pairs:
                codes = [table["base",slot,pad],table[v,1-slot,pad] if v in NAMES
                         else table["base",slot,pad]]
                pointers = [base+off, base+((off+16)%4096 if v=="offset" else off)]
                first = rng.getrandbits(1)
                times = [0,0]
                for pos in (first,1-first):
                    times[pos] = timer(pointers[pos],codes[pos])
                samples.append((v,pad,off,slot,first,*times))
        rows[tag] = dict(calls=calls,spent=w.spent,status=expected[0],pairs=samples)
        print(tag,*[round(median(s[-1]/s[-2] for s in samples if s[0]==n),3)
                    for n in (*NAMES,"same","offset")],flush=True)
    return dict(cpu=platform.processor(),system=platform.platform(),python=platform.python_version(),
                seed=seed,rounds=rounds,bench=digest(OUT/"paired.dll"),dll=digest(OUT/"variants.dll"),
                columns=["variant","code_pad","base_offset","base_slot","first","ref_ns","other_ns"],
                cases=rows)


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--proposals",action="store_true")
    parser.add_argument("--work",type=Path)
    parser.add_argument("--seed",type=int)
    parser.add_argument("--rounds",type=int,default=7)
    opts = parser.parse_args()
    need(1<=opts.rounds<=50,"rounds")
    samples = list(workloads(opts.proposals))
    blobs = compile_all()
    checks,dll,table = validate(blobs,samples)
    report = dict(proposals=opts.proposals,tests=checks,
                  blobs={k:[len(x),digest(OUT/("var_"+k+".bin"))] for k,x in blobs.items()})
    label = "variants"
    if opts.work:
        boot_all(samples,opts.work)
    if opts.seed is not None:
        report["timing"]=measure(samples,table,opts.seed,opts.rounds)
        label+=f"-{opts.seed}"
    (OUT/(label+".json")).write_text(json.dumps(report,separators=(",",":"))+"\n",
                                      encoding="ascii",newline="\n")
