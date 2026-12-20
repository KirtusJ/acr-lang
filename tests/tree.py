"""Link the two dispatch theorems to the engine bytes and check the terminal addresses."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
from elftools.elf.elffile import ELFFile
import unicorn as uc
from unicorn import x86_const as reg
from lean import LEAN, need, mutation, PROOF, OUT, ROOT
from isa_check import new_cpu, CODE, exercise
import cli
from guest import digest


NAMES=["return","const","put","high","get8","get64","plus","minus","product",
       "divide","remainder","and","or","xor","left","right","eq","lt","select","require",
       "Lif","Ljump","Lend","Lrepeat","Lmemory","inconsistent"]


def read_target(name):
    out=Path("out")
    src=out/(name+"-symbols.s")
    obj=src.with_suffix(".o")
    aliases="".join(f".set target{i}, .{s}\n" for i,s in enumerate(NAMES))
    src.write_text(f'.include "engine/{name}.s"\n'+aliases,encoding="ascii")
    subprocess.run([os.getenv("CLANG","clang"),"-c","-target","x86_64-unknown-none-elf",
                    src,"-o",obj],check=True)
    with obj.open("rb") as stream:
        elf=ELFFile(stream)
        code=elf.get_section_by_name(".text").data()
        if code!=(out/(name+".bin")).read_bytes() or elf.get_section_by_name(".rela.text"):
            raise ValueError("text or relocations")
        symbols={s.name:s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
    addrs=[symbols["target"+str(i)] for i in range(len(NAMES))]
    ends=(symbols[".fetch"]+65,symbols[".const"],symbols[".extended"],symbols["target20"])
    return code,addrs,ends

def literal(name):
    b,a,(x,y,z,w)=read_target(name)
    if x!=651 or w-z!=53:
        raise ValueError("boundaries")
    return (f"def {name} : Code :=\n  ⟨{y}, {hex(int.from_bytes(b[x:y],'little'))},\n"
            f"   {z}, {hex(int.from_bytes(b[z:w],'little'))},\n   {a}⟩\n")

def routes():
    # Independent explicit relation from the opcode tables to handler names.
    targets={i:"inconsistent" for i in range(256)}
    for lo,names in [
            (0,"return const put high get8 get64"),
            (0x10,"plus minus product divide remainder and or xor left right"),
            (0x20,"eq lt select require"),
            (0x30,"Lif Ljump Lend Lrepeat")]:
        targets.update(enumerate(names.split(),lo))
    targets.update(dict.fromkeys(range(0x40,0x46),"Lmemory"))
    return targets


def trace(code,targets,ends):
    literals=dict(zip(NAMES,targets,strict=True))
    need(len(set(targets))==len(targets),"distinct handlers")
    start,stop,extended,last=ends
    at=code[start-44:start]
    need(at==bytes.fromhex(
        "440fb65c3500 440fb6443501 440fb64c3502 440fb6543503 "
        "4183e00f 4183e10f 4183e20f 4a8b04cf 4a8b0cd7"),"prelude")
    cpu=new_cpu(code)
    preserved=[reg.UC_X86_REG_RAX,reg.UC_X86_REG_RCX,reg.UC_X86_REG_R11]
    def stop_at(cpu,where,length,_):
        pc=where-CODE
        if (start<=pc<stop) or (extended<=pc<last):
            return
        cpu.emu_stop()
    cpu.hook_add(uc.UC_HOOK_CODE,stop_at)
    for opcode,handler in routes().items():
        for flags in (0x02,0x8d7):
            cpu.reg_write(reg.UC_X86_REG_EFLAGS,flags)
            saved=(0x1122334455667788,0xff00112233445566,opcode)
            for r,v in zip(preserved,saved):
                cpu.reg_write(r,v)
            cpu.emu_start(CODE+start,CODE+len(code),count=65)
            need(cpu.reg_read(reg.UC_X86_REG_RIP)==CODE+literals[handler],"destination")
            need(all(cpu.reg_read(r)==v for r,v in zip(preserved,saved)),"operand preservation")


def proof(src):
    with tempfile.TemporaryDirectory() as tmp:
        file=Path(tmp)/"Dispatch.lean"
        def invoke(s):
            file.write_bytes(s.encode())
            return subprocess.run([LEAN,"-s","48000",file.name],cwd=tmp,capture_output=True,
                                  text=True,encoding="utf8",timeout=360)
        ok=invoke(src)
        need(ok.returncode==0 and not ok.stderr and ok.stdout.splitlines()==[
            "'Emperor.Dispatch."+n+"_dispatch' depends on axioms: [propext, Quot.sound]"
            for n in ("compact","tree")],"unexpected proof or assumptions "+ok.stdout[:450])
        # A reachable displacement, a hole in the opcode table and a lowered step limit.
        short=src.split("theorem compact_dispatch")[0]
        for a,b,term in [
                ("000001ff840fdb8545","000001fe840fdb8545","compact 0"),
                ("if x < 6 then","if x < 7 then","tree 6"),
                ("run c x 29 651 == ","run c x 27 651 == ","compact 69")]:
            res=invoke(mutation(short,a,b)+"example : correct "+term+
                       " = true := by decide +kernel\nend Emperor.Dispatch\n")
            need(res.returncode!=0 and "error:" in res.stdout and "decide" in res.stdout,
                 "negative control "+term+" "+res.stdout[:200])
        return ok.stdout.splitlines()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--measured",action="store_true",
                        help="require the exact engines used in the archived dispatch measurements")
    args=parser.parse_args()
    need(ROOT==Path.cwd(),"run in the repository root")
    file=PROOF/"Dispatch.lean"
    src=file.read_text(encoding="utf8")
    prior=json.loads((ROOT/"evidence/dispatch/dispatch_804721.json").read_bytes())
    reports={}
    for name,key in (("compact","base"),("tree","tree")):
        blob=OUT/(name+".bin")
        measured=digest(blob)==prior["engines"][key]["sha256"]
        if args.measured:
            need(measured, name+" differs from the measured engine")
        if not measured:
            print(name, "differs from the archived build. Checking the current dispatch windows.")
        need(src.count(literal(name))==1,"Lean window or destination differs")
        code,addrs,ends=read_target(name)
        trace(code,addrs,ends)
        reports[name]=dict(bytes=len(code),sha256=digest(blob),windows=ends,
                           targets=dict(zip(NAMES,addrs)),transfers=512)
        print(name,"512 emulated transfers",flush=True)
    claims=proof(src)
    tree=(OUT/"tree.bin").read_bytes()
    trials=exercise(True,True,candidate=tree)
    exe=OUT/"emperor-tree.exe"
    need(exe.read_bytes().count(tree)==1,"runner bytes")
    with tempfile.TemporaryDirectory() as tmp:
        calls=cli.check(Path(tmp),exe)
    result=dict(proof=digest(file),engines=reports,claims=claims,negative=3,
                executable=digest(exe),emulations=trials,processes=calls)
    (OUT/"dispatch-proof.json").write_bytes((json.dumps(result,indent=2)+"\n").encode())
    print("two checked dispatchers, three controls,",calls,"CLI processes")


if __name__=="__main__":
    main()
