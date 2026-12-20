"""Emit Emperor Profile 1 cells. General grid kernels, no game rules."""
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
def emit_grid():
    # Width, height, flat index, direction (E,S,W,N). Sentinel 255.
    for i in range(4):read(i,i)
    const(4,1);const(5,255);const(6,4)
    lt(3,6);require();op(18,6,0,1);lt(6,5);require();lt(2,6);require()
    op(20,7,2,0) # column
    sub(8,0,4)
    for d in range(4):
        const(9,d);eq(3,9);branch()
        if d==0:eq(7,8)
        if d==1:sub(10,6,0);lt(2,10)
        if d==2:const(10,0);eq(7,10)
        if d==3:lt(2,0)
        branch()
        if d==1:add(5,2,0)
        else:
            alt()
            (add if d==0 else sub)(5,2,0 if d==3 else 4)
        end();end()
    op(0,5);move=save('move',4,0)
    # Sprite list to picking buffer. Last sprite on top. IDs start at 1.
    read(0,0);const(1,1);const(2,1)
    loop(0);op(4,3,1);op(0x44,1,3);add(1,1,2);done()
    op(0,0);return move,save('raster',225,224)
if __name__=='__main__':
    from native import run
    m,r=emit_grid()
    for w,h in [(1,1),(7,5),(16,14),(12,20)]:
        for i in range(w*h):
            for d,delta in enumerate([1,w,-1,-w]):
                j=i+delta
                wall=[i%w==w-1,j>=w*h,i%w==0,j<0][d]
                a=run(m,bytes([w,h,i,d]))
                assert a[0]==0 and a[3]==(255 if wall else j),a
    print('2000 movement checks OK',run(m,bytes([16,14,12,1])))
    for n in range(225):
        s=[(i*13)%177 for i in range(n)]
        expected=[0]*224
        for i,x in enumerate(s):expected[x]=i+1
        a=run(r,bytes([n]+s).ljust(225,b'\0'))
        assert a[0]==0 and a[5]==expected,a
    print('225 raster checks OK',a[:5])
    assert run(r,bytes([2,0,224]).ljust(225,b'\0'))[0]==36
    assert run(r,bytes([225])*225)[0]==38
    assert run(m,bytes([16,14,0,4]))[0]==37
    print('Invalid sprite, count and direction rejected')
