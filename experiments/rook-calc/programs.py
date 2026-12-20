"""Generate the kernel policy and three restartable jobs as Emperor Profile 1 images."""
from emit import *

def isit(reg,n):
    const(14,n);eq(reg,14);branch()

def policy():
    # cursor, full, cooldown, paused, quarantine bitmap, last failed task+1, command
    for i in range(7):read(i,i)
    for i,n in enumerate([3,2,4,2,8,4]):
        const(14,n);lt(i,14);require()
    const(7,1);const(8,0);const(9,3)
    # Failure wins over simultaneous recovery.
    isit(6,ord('r'));const(4,0);end()
    isit(6,ord('p'));op(0x17,3,3,7);end()
    for i in range(3):
        isit(5,i+1);const(10,1<<i);op(0x16,4,4,10);end()
    # 0=producer, 1=consumer, 2=beacon, 3=idle, 4=halt
    const(10,3)
    isit(6,ord('h'));const(9,4);alt()
    isit(3,0)
    lt(8,2);branch();sub(2,2,7);end()
    # eligibility = mailbox state plus beacon if its timer expired
    add(11,1,7)
    isit(2,0);const(12,4);add(11,11,12);end()
    const(12,7);op(0x17,12,12,4);op(0x15,11,11,12)
    loop(10,3)
    eq(9,10);branch()
    op(0x18,12,7,0);op(0x15,12,12,11)
    lt(8,12);branch();copy(9,0);end()
    add(0,0,7);op(0x14,0,0,10)
    end();done()
    isit(9,2);const(2,3);end()
    end();end()
    for i in range(5):out(i,i)
    op(0,9)
    return save('policy',7,5)

def job(name):
    # Every task gets only its private byte and a message argument.
    read(0,0)
    if name=='sink':read(1,1);op(0x17,0,0,1)
    else:
        const(1,1);add(0,0,1);const(1,256);op(0x14,0,0,1)
    out(0,0);op(0,0)
    return save(name,2,1)

if __name__=='__main__':
    policy()
    for n in ['source','sink','beacon']:job(n)
