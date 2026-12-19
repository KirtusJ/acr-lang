"""Small cell emitter for the bundled Emperor Profile 1 images."""
import struct
from pathlib import Path
cells=[]
def op(code,x=0,y=0,z=0,k=0):cells.append(struct.pack('<BBBBI',code,x,y,z,k))
def const(r,n):op(1,r,k=n)
def read(r,i):const(15,i);op(4,r,15)
def save(name,ins,outs):
    blob=struct.pack('<8sHHHH',bytes.fromhex('a743521a01010000'),len(cells),ins,outs,0)+b''.join(cells)
    Path(name+'.emp').write_bytes(blob)
    cells.clear()
    return blob
def lt(a,b):op(0x21,0,a,b)
def eq(a,b):op(0x20,0,a,b)
def require():op(0x23)
def branch():op(0x30)
def alt():op(0x31)
def end():op(0x32)
def loop(r,k=224):op(0x33,0,r,k=k)
def done():op(0x32,1)
def add(a,b,c):op(16,a,b,c)
def sub(a,b,c):op(17,a,b,c)
def copy(a,b):op(2,a,b)
def out(a,i):const(15,i);op(0x44,a,15)
