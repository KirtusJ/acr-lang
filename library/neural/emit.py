"""Profile 1 integer dense layer tiles, eight rows of sixteen coefficients."""
from pathlib import Path
import struct

HERE = Path(__file__).resolve().parent


def tile(readout):
    cells = []
    def x(op,a=0,b=0,c=0,k=0):
        cells.append(struct.pack("<4BI",op,a,b,c,k))
    def const(r,v):
        x(1,r,k=v)
    # 0 = zero, 1 = one, 2 = stride 16, 3 = input offset, 4 = state sum,
    # 5 = debias, 6 = row count, 7 = row, 8 = matrix cursor, 9 = accumulator
    const(1,1)
    const(2,16)
    const(10,65)
    x(0x33,0,2,k=16)
    x(4,11,3)
    x(0x21,0,11,10)
    x(0x23)
    x(0x10,4,4,11)
    x(0x10,3,3,1)
    x(0x32,1)
    const(5,128)
    x(0x12,5,4,5)
    const(6,8)
    const(8,32)
    x(0x33,0,6,k=8)
    const(3,0)
    const(9,0)
    x(0x33,0,2,k=16)
    x(4,10,3)
    x(4,11,8)
    x(0x12,10,10,11)
    x(0x10,9,9,10)
    x(0x10,3,3,1)
    x(0x10,8,8,1)
    x(0x32,1)

    # Subtract the 128*sum(input) offset only after adding 131072.
    const(12,131072)
    x(0x10,9,9,12)
    x(0x11,9,9,5)
    if readout:
        x(0x10,10,7,7)
        x(0x10,10,10,2)
        x(4,11,10)
        x(0x10,10,10,1)
        x(4,10,10)
        x(0x18,10,10,6)
        x(0x10,11,11,10)
        const(10,32768)
        x(0x10,9,9,10)
        base,limit,shift = 131072+32768*64,65535,4
    else:
        x(0x10,10,7,2)
        x(4,11,10)
        x(0x10,10,10,6)
        x(4,10,10)
        x(0x10,11,11,10)
        base,limit,shift = 131072+256*64,4096,6
    const(13,6)
    x(0x18,11,11,13)
    x(0x10,9,9,11)
    const(12,base)
    const(13,base+limit)
    x(0x21,1,9,12)
    x(0x22,9,12,1)
    x(0x21,1,13,9)
    x(0x22,9,13,1)
    x(0x11,9,9,12)
    const(10,shift)
    x(0x19,9,9,10)
    if readout:
        const(10,255)
        x(0x15,11,9,10)
        const(10,256)
        x(0x10,11,11,10)
        x(0x19,10,9,6)
        x(0x18,9,11,10)
        x(0x12,10,7,6)
        x(0x45,9,10)
    else:
        x(0x44,9,7)
    x(0x10,7,7,1)
    x(0x32,1)
    x(0)
    return struct.pack("<4sBBHHHHH",b"\xa7CR\x1a",1,1,0,len(cells),160,64 if readout else 8,0)+b"".join(cells)


if __name__=="__main__":
    for i,name in enumerate(["state","weight"]):
        (HERE/(name+".emp")).write_bytes(tile(i))
