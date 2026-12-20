"""Emit four Emperor profile 1 services. See ABI.md for framing."""
from emit import *

def when(r,k):
    const(14,k);eq(r,14);branch()

def number():
    # Pass 1 checks the entire field before doing any arithmetic.
    # r0 length, r1 index, r2 token, r3 minus flag, r4 point flag,
    # r5 digits, r6 fraction length, r7 one, r8 zero, r9 ten, r10 mantissa
    read(0,0);const(1,1);const(7,1);const(9,10)
    loop(0,32);op(4,2,1)
    when(2,45);eq(1,7);require();copy(3,7)
    alt();when(2,46);eq(4,8);require();copy(4,7)
    alt()
    const(11,47);lt(11,2);require();const(11,58);lt(2,11);require()
    add(5,5,7);add(6,6,4)
    end();end();add(1,1,7);done()
    lt(8,5);require()
    const(1,1);const(11,47);const(12,48)
    loop(0,32);op(4,2,1);lt(11,2);branch()
    sub(2,2,12);op(18,10,10,9);add(10,10,2)
    end();add(1,1,7);done()
    out(3,0);out(6,1);op(0,10)
    save('number',33,2)

def exact():
    # op, x, y -> checked result and 20-digit reply
    read(0,0)
    for i in (1,2):const(15,8*i-7);op(5,i,15)
    const(3,10);lt(0,3);require();const(7,1)
    for i,code in enumerate([16,17,18,19,20,None,None,21,22,23]):
        if code:
            when(0,i);op(code,4,1,2);end()
    # Euclidean algorithm, at most 93 nontrivial divisions for uint64.
    for i in [5,6]:
        when(0,i);copy(4,1);copy(5,2)
        const(6,96);loop(6,96);lt(8,5);branch()
        op(20,9,4,5);copy(4,5);copy(5,9);end();done()
        eq(5,8);require()
        if i==6:
            lt(8,4);branch();op(19,4,1,4);op(18,4,4,2);end()
        end()
    const(0,20);copy(5,4);const(6,48)
    loop(0,20);sub(0,0,7);op(20,9,5,3);add(9,9,6)
    op(0x44,9,0);op(19,5,5,3);done();op(0,4)
    save('exact',17,20)

def guide():
    # Group 1..17, tool 0..9, arity 1..20, accepted operands 0..arity.
    for i in range(4):read(i,i)
    for i,limit in enumerate((18,10,21)):
        const(5,limit);lt(i,5);require()
    lt(8,0);require();lt(8,2);require()
    const(7,1);add(5,2,7);lt(3,5);require()
    sub(0,0,7);const(5,10);op(18,0,0,5);add(0,0,1)
    # Return the next 1-based field, or zero for execution.
    eq(3,2);branch();const(3,0);alt();add(3,3,7);end()
    out(3,0);op(0,0)
    save('guide',4,1)

def sequence():
    # Translate a whole plan of menu digits into ordered service IDs.
    # No operand is requested until every step has been admitted.
    read(0,0);lt(8,0);require()
    const(1,1);const(7,1)
    loop(0,8);op(4,2,1)
    const(3,48);lt(3,2);require();const(3,57);lt(2,3);require()
    for i,service in enumerate([10,11,12,13,23,24,16,37],1):
        when(2,48+i);const(4,service);end()
    op(0x44,4,5);add(5,5,7);add(1,1,7);done()
    op(0,0);save('sequence',9,8)

if __name__=='__main__':number();exact();guide();sequence()
