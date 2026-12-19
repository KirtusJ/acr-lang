from grid import *
def emit_snake():
    # Candidate, length, fruit, random start, ordered body.
    for i in range(4):read(i,i)
    const(4,1);const(5,224);const(6,0);const(7,0)
    lt(6,1);require();lt(1,5);require();lt(2,5);require()
    lt(3,5);require()
    lt(0,5);branch();alt();const(7,2);end()
    # Grow iff candidate reaches fruit. All other moves drop the old tail.
    copy(8,1);eq(0,2);branch();add(1,1,4);const(7,1)
    alt();sub(8,8,4);end()
    const(9,4);const(10,3)
    loop(8,223)
    op(4,11,9);lt(11,5);require()
    eq(11,0);branch();const(7,2);end()
    op(0x42,4,11);op(0x44,11,10)
    add(9,9,4);add(10,10,4);done()
    # On terminal collision the caller retains the previous state.
    eq(7,4);branch()
    op(0x42,4,0)
    eq(1,5);branch();const(7,3);const(2,255)
    alt()
    # Scan from supplied start. Stay on the first free cell.
    loop(1,223);op(0x40,12,3);add(3,3,12);op(20,3,3,5);done()
    copy(2,3);end();end()
    out(1,0);out(2,1);out(0,2);op(0,7)
    return save('snake',228,226)
if __name__=='__main__':emit_snake()
