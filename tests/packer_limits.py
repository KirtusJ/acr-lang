"""Exact-cost boundaries for the packer, independent of its reference function."""
from collections import Counter

from direct import Engine, blocks
from reference import Independent, build
from guest import OUT, need
from packer import packer, CAP, meaning

UNIT=[(1,0,0,0,1)]
IF=[(0x30,0,0,0,0)]
ELSE=[(0x31,0,0,0,0)]
END=[(0x32,0,0,0,0)]


def repeat(k,body,immediate=False):
    return [(0xb3 if immediate else 0x33,0,0,0,k)]+body+[(0x32,1,0,0,0)]


def branch(left,right):
    return IF+left+ELSE+right+END


def core(leaf,mask):
    # For a five-step leaf the inner sequence costs 1022. Each stage of
    # the next loop sends c to 4c+6, quadrupling c+2. The last repeat
    # contributes 4c+5. Total 2^20 - 3 before adjoining other records.
    body=UNIT+repeat(15,repeat(11,leaf))
    for bit in range(4):
        if mask & (1<<bit):
            body=repeat(4,body,True)
        else:
            body=UNIT+repeat(4,body)
    return repeat(4,body)


def cases():
    # A negative position is an offset relative to the record count.
    # Count itself denotes a refusal at the implicit final return.
    five=repeat(4,[])
    for mask in (0,5,10,15):
        for d,at in [(2,None),(3,0),(4,-1)]:
            yield repeat(d-1,[])+core(five,mask),at
    for mask in (0,5,15):
        big,small=core(five,mask),repeat(7,[])
        for a,b in [(big,small),(small,big)]:
            for d,at in [(0,None),(1,0),(2,-1)]:
                yield UNIT*d+branch(a,b),at
    for mask in (0,15):
        for reverse in (False,True):
            for k,at in [(1,None),(2,None),(3,-1)]:
                a,b=repeat(2,[]),repeat(k,[])
                leaf=branch(b,a) if reverse else branch(a,b)
                yield UNIT*2+core(leaf,mask),at
    for mask in (0,6,15):
        for d,at in [(2,-1),(3,-1),(4,-2)]:
            yield IF+repeat(d-1,[])+core(five,mask)+END,at
    for mask in (0,9,15):
        for d,at in [(0,None),(1,0),(2,-1)]:
            yield UNIT*d+repeat(1,core(five,mask)),at


def main():
    engine=Engine(compact=True)
    rust=Independent(build(False))
    counts=Counter()
    for records,at in cases():
        req=packer.request(1,0,0,0,1,records)
        r=engine.run(packer.PACK,req,CAP)
        need(r==rust.run(packer.PACK,req,CAP)==blocks.run(packer.PACK,req,CAP).encode(),
             "implementations")
        status,n,data=meaning(r)
        need(status==0 and len(data)==256,"producer trap")
        if at is None:
            need(24<=n<=256 and not any(data[n:]),"result")
            image=data[:n]
            need(blocks.decode(image).bound==CAP,"exact limit")
            probe=engine.run(image,b"",0)
            need(probe[0]==32 and int.from_bytes(probe[24:28],"little")==CAP,"probe")
            counts["limit"]+=1
        else:
            i=len(records)+at
            need(n==((23<<32)|(i<<16)) and not any(data),(i,n))
            counts[str(at)]+=1
    # Respectively four equal-cost expressions, six permutations,
    # eight ties or smaller alternatives, no accepted overflowing arm,
    # and three single-iteration wrappers.
    need(counts=={"limit":4+6+8+3,"0":4+6+3,"-1":4+6+4+6+3,"-2":3},counts)
    print(counts)


if __name__=="__main__":
    main()
