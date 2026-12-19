"""Call the linked guest fold helpers directly with observable private counters.

This emulates individual x86 routines under the documented private calling
convention. It also demonstrates what stale caller state would mean.
"""
from hashlib import sha256
import struct
from elftools.elf.elffile import ELFFile
import unicorn as uc
from unicorn import x86_const as x

from receipt6 import OUT, ROOT, read, need
import sequence as seq

MASK=(1<<64)-1
STACK=0x100000
TOP=STACK+0x3fc8
RW=uc.UC_PROT_READ|uc.UC_PROT_WRITE


def q(n):
    return struct.pack("<Q",n)


class Machine:
    def __init__(self):
        p=OUT/"fold.elf"
        doc=read(ROOT/"evidence/b8/fold-live.json")
        need(sha256(p.read_bytes()).hexdigest()==doc["elf"],"expected linked image")
        self.m=m=uc.Uc(uc.UC_ARCH_X86,uc.UC_MODE_64)
        with p.open("rb") as f:
            img=ELFFile(f)
            self.addr={s.name:s["st_value"] for s in img.get_section_by_name(".symtab").iter_symbols()}
            for name,perm in [(".text",uc.UC_PROT_READ|uc.UC_PROT_EXEC),(".data",RW)]:
                sec=img.get_section_by_name(name)
                base=sec["sh_addr"]
                size=(len(sec.data())+4095)&~4095
                m.mem_map(base,size)
                m.mem_write(base,sec.data())
                m.mem_protect(base,size,perm)
        m.mem_map(STACK,16384,RW)
        self.end=self.addr["_start"]
        self.ctx=self.addr["context"]
        self.a=self.addr["boxes"]
        self.b=self.a+16384
        need(self.ctx==self.b+16384,"box layout")

    def fresh(self,length,credit,width=8):
        m=self.m
        m.mem_write(self.a,bytes(32768+128))
        for where,img in [(self.a,seq.A),(self.b,seq.B)]:
            m.mem_write(where+496,struct.pack("<I",len(img)))
            m.mem_write(where+1024,img)
        m.mem_write(self.ctx,q(length)+q(width)+q(credit))

    def counters(self):
        return struct.unpack("<7Q",self.m.mem_read(self.ctx,56))

    def call(self,label,offer=0):
        m=self.m
        m.reg_write(x.UC_X86_REG_RSP,TOP)
        m.reg_write(x.UC_X86_REG_R12,self.ctx)
        m.reg_write(x.UC_X86_REG_RBX,self.b)
        m.reg_write(x.UC_X86_REG_RAX,offer)
        m.reg_write(x.UC_X86_REG_EFLAGS,2)
        m.mem_write(TOP,q(self.end))
        m.emu_start(self.addr[label],self.end,count=2000000)
        need(m.reg_read(x.UC_X86_REG_RIP)==self.end and
             m.reg_read(x.UC_X86_REG_RSP)==TOP+8 and
             m.reg_read(x.UC_X86_REG_R12)==self.ctx,label)
        if label==".charge":
            return m.reg_read(x.UC_X86_REG_EFLAGS)&1
        return m.reg_read(x.UC_X86_REG_EAX)


def main():
    vm=Machine()
    for budget in [0,1,30,31,32,(1<<20)-1,1<<20,(1<<20)+1,1<<32,MASK]:
        vm.fresh(0,budget)
        need(vm.call(".flow_init")==0,"empty initialization")
        need(vm.counters()==(0,216,budget,2,0,3,0),"probes")
        raw=seq.blocks.run(seq.B,seq.ZERO,min(1<<20,budget))
        need(vm.call(".flow_push")== (6 if raw.status==0 else 4),"finish")
        need(vm.counters()==(0,216,budget-raw.spent,3,raw.spent,3,0),"final charge")
        snapshot=vm.m.mem_read(vm.a,32768+128)
        need(vm.call(".charge")==1 and vm.m.mem_read(vm.a,32768+128)==snapshot,"extra call")
        need(vm.call(".flow_push")==5,"second finish")
    for n in [1,2,26,27,28,53,54,55,2**29-1]:
        vm.fresh(8*n,MASK)
        need(vm.call(".flow_init")==0,"valid input length")
        need(vm.counters()==(8*n,216,MASK,2,0,3+(n+26)//27,0),"ceiling")
        need(vm.call(".flow_push",min(n,27)*8-1)==5 and vm.counters()[3]==2,"short batch")
    for size in [1,7,9,2**32-1,2**32,2**32+8,MASK]:
        vm.fresh(size,1000)
        need(vm.call(".flow_init")==7 and vm.counters()[3]==0,"malformed length")
    for seen,dirty,phase in [(0,False,0),(1,False,3),(0,True,3),(1,True,0)]:
        vm.fresh(8,1000)
        if dirty:
            vm.m.mem_write(vm.a+512,seq.state(0,0,0,1))
        vm.m.mem_write(vm.ctx+80,q(seen))
        need(vm.call(".flow_init")==0,"probe")
        vm.m.mem_write(vm.a+552,q(9))
        need(vm.call(".flow_push",8)==phase,"seeded update")
        if phase:
            need(vm.counters()[6]==0,"accepted stale prefix")
        else:
            need(vm.counters()[6]==8 and vm.call(".flow_push")==6,"accepted length")
            result=int.from_bytes(vm.m.mem_read(vm.b+16,8),"little")
            need(result==(8 if dirty else 0),"caller obligation")
    print("10 terminal budgets, 9 batch limits, 7 format failures and 4 initial states checked")


if __name__=="__main__":
    main()
