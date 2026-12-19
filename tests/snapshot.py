"""Observe the linked guest application's engine entries in bounded CPU emulation."""
from collections import Counter
from hashlib import sha256
import struct
import json
from elftools.elf.elffile import ELFFile
import unicorn as uc
from unicorn import x86_const as x

from construct import (run, Engine, rows, CHECK, MAKER, ROOT, OUT, digest, need,
                       gold, word, link)


def simulate(elf, disturb=False):
    cpu=uc.Uc(uc.UC_ARCH_X86,uc.UC_MODE_64)
    with elf.open("rb") as f:
        image=ELFFile(f)
        labels={s.name:s["st_value"] for s in image.get_section_by_name(".symtab").iter_symbols()}
        start=image["e_entry"]
        for seg in image.iter_segments():
            need(seg["p_type"]=="PT_LOAD" and seg["p_flags"] in (5,6),"segment")
            addr=seg["p_vaddr"]
            extent=(seg["p_memsz"]+4095)&-4096
            cpu.mem_map(addr,extent)
            cpu.mem_write(addr,seg.data())
            cpu.mem_protect(addr,extent,uc.UC_PROT_READ |
                            (uc.UC_PROT_EXEC if seg["p_flags"]==5 else uc.UC_PROT_WRITE))
    cpu.mem_map(0x100000,16384,uc.UC_PROT_READ|uc.UC_PROT_WRITE)
    cpu.reg_write(x.UC_X86_REG_RSP,0x104000)
    cpu.reg_write(x.UC_X86_REG_EFLAGS,2)
    read=lambda p,n:bytes(cpu.mem_read(p,n))
    reg=cpu.reg_read
    flat=(OUT/"compact.bin").read_bytes()
    need(read(labels["engine"],len(flat))==flat,"installed engine")
    stages={labels["maker"]:"M",labels["checker"]:"C",labels["product"]:"P"}
    calls=[]
    buffer=bytearray()
    exits=[]
    faults=[]

    def enter(machine,pc,size,user):
        a=reg(x.UC_X86_REG_RCX)
        row=reg(x.UC_X86_REG_R15)
        i=(row-labels["rows"])//32
        n,l,f=struct.unpack("<III",read(a+496,12))
        need(a in stages and n<=8208 and l<=256,"request")
        calls.append((i,stages[a],read(a+1024,n),read(a+512,l),f))

    def syscall(machine,user):
        num=reg(x.UC_X86_REG_RAX)
        fd=reg(x.UC_X86_REG_RDI)
        if num==60:
            exits.append(fd)
            machine.emu_stop()
            return
        need(num==1 and fd==1,"write only")
        p=reg(x.UC_X86_REG_RSI)
        size=reg(x.UC_X86_REG_RDX)
        need(0<size<=584 and len(buffer)<100000,"bounded output")
        # Force a short write. End the line before changing the unused copy.
        count=min(size,211)
        data=read(p,count)
        buffer.extend(data)
        if disturb and data.endswith(b"\n") and calls[-1][1]=="C":
            a=labels["maker"]+32+28
            machine.mem_write(a,bytes([read(a,1)[0]^1]))
            faults.append(calls[-1][0])
        machine.reg_write(x.UC_X86_REG_RAX,count)
        machine.reg_write(x.UC_X86_REG_RCX,reg(x.UC_X86_REG_RIP)+2)
        machine.reg_write(x.UC_X86_REG_R11,reg(x.UC_X86_REG_EFLAGS))

    hook=labels["engine"]
    cpu.hook_add(uc.UC_HOOK_CODE,enter,begin=hook,end=hook)
    cpu.hook_add(uc.UC_HOOK_INSN,syscall,None,1,0,x.UC_X86_INS_SYSCALL)
    cpu.emu_start(start,0,count=3000000)
    need(exits==[0],"missing halt")
    need(len(faults)==(43 if disturb else 0),"intervention count")
    return calls,buffer.decode("ascii").splitlines()


def expected():
    # Independent of any trace labels and actual branch decisions.
    for n,(k,x,m,c,p,i,z) in enumerate(rows()):
        yield n,"M",MAKER,word(k),m
        if 31<=m<=1048576:
            snap=bytearray(gold(k))
            snap[i]^=z
            yield n,"C",CHECK,bytes(snap)+word(k),c
            if 45<=c<=1048576 and z==0:
                yield n,"P",gold(k),word(x),p


def main():
    doc,trace=run(Engine(compact=True))
    baseline=OUT/"construct.elf"
    target=list(expected())
    need(len(target)==115,"call count")
    for test in (False,True):
        need(simulate(baseline,test)==(target,trace),"normal path")
    source=(ROOT/"pcpos/construct.s").read_text(encoding="utf8")
    mark="lea rsi,[r13+512]"
    need(source.count(mark)==1,"mutant site")
    alt=OUT/"maker_copy.s"
    alt.write_text(source.replace(mark,"lea rsi,[r12+32]"),encoding="utf8",newline="\n")
    mutant=link("maker_copy",alt,OUT/"compact.bin")
    need(simulate(mutant)==(target,trace),"no discrimination control")
    changed,output=simulate(mutant,True)
    need(len(changed)==len(target) and len(output)==len(trace),"trace lengths")
    diff=Counter()
    for a,b in zip(target,changed):
        if a!=b:
            i,stage,buf,data,f=a
            need(stage=="P" and b==(i,stage,buf[:28]+bytes([buf[28]^1])+buf[29:],data,f),
                 "unexpected changed call")
            diff[stage]+=1
    need(diff=={"P":26},"snapshot reuse control")
    n=sum(a!=b for a,b in zip(output,trace))
    need(n>0 and all(a.startswith("EMP6 P ") for a,b in zip(output,trace) if a!=b),
         "output control")
    report=dict(original=doc["elf"],altered=digest(mutant),entries=len(target),
                disturbed=43,different_product_images=diff["P"],different_lines=n,
                trace=sha256(("\n".join(trace)+"\n").encode()).hexdigest())
    (OUT/"snapshot.json").write_bytes((json.dumps(report,indent=2)+"\n").encode())
    print(report)


if __name__=="__main__":
    main()
