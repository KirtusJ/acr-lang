"""Emit a checked 32-byte line editor as a Profile 1 transducer."""
from pathlib import Path
import struct

HERE = Path(__file__).resolve().parent


def emit():
    cells=[]
    def x(op,a=0,b=0,c=0,k=0):
        cells.append(struct.pack("<4BI",op,a,b,c,k))
    def lit(i,n): x(1,i,k=n)
    def load(i,n): lit(14,n); x(4,i,14)
    def start(i): lit(14,i); x(0x20,0,2,14); x(0x30)
    def end(): x(0x32)
    def add(i,j,k): x(0x10,i,j,k)
    def sub(i,j,k): x(0x11,i,j,k)
    def lt(i,j): x(0x21,0,i,j)
    def require(): x(0x23)
    def yes(): x(0x30)
    def repeat(n): x(0x33,0,n,k=32)
    def done(): x(0x32,1)

    # r0=zero r1=one r2=key r3=argument r4=len r5=cursor r6=capacity
    lit(1,1); x(4,2,0); x(4,3,1); load(4,2); load(5,3); lit(6,32)
    lit(14,33); lt(4,14); require(); sub(7,4,5)
    lit(14,16); lt(2,14); require()
    lit(8,8); lit(10,127)
    repeat(4)
    x(4,11,8); lt(11,10); require(); sub(12,11,6)
    x(0x42,11,13)
    add(13,13,1); add(8,8,1)
    done()

    # Open the gap from the right. Never touch offset 32 in the text buffer.
    start(1)
    sub(12,3,6); lt(3,10); require()
    lt(4,6); yes()
    x(2,8,4)
    repeat(7)
    sub(9,8,1); x(0x40,11,9); x(0x42,11,8); x(2,8,9)
    done()
    x(0x42,3,5); add(4,4,1); add(5,5,1)
    x(0x31); lit(15,16); end()
    end()

    start(2); lt(0,5); yes(); sub(5,5,1); end(); end()
    start(3); lt(5,4); yes(); add(5,5,1); end(); end()
    start(4); lit(5,0); end()
    start(5); x(2,5,4); end()
    # Convert a valid backspace to a forward delete.
    start(6); lt(0,5); yes(); sub(5,5,1); lit(2,7); end(); end()
    start(7); lt(5,4); yes()
    sub(4,4,1); sub(7,4,5); x(2,8,5)
    repeat(7)
    add(9,8,1); x(0x40,11,9); x(0x42,11,8); x(2,8,9)
    done()
    end(); end()
    start(8); lit(5,0); lit(4,0); end()
    lit(14,8); lt(14,2); x(0x22,15,2,0)
    # Only live characters are staged. All omitted bytes including tail are zero.
    lit(8,2); x(0x44,4,8); lit(8,3); x(0x44,5,8)
    lit(8,8); lit(13,0)
    repeat(4); x(0x40,11,13); x(0x44,11,8); add(13,13,1); add(8,8,1); done()
    x(0,15)
    return struct.pack("<4sBBHHHHH",b"\xa7CR\x1a",1,1,0,len(cells),40,40,0)+b"".join(cells)


if __name__=="__main__":
    (HERE/"line.emp").write_bytes(emit())
