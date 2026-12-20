from native import run
from snake import emit_snake
from grid import emit_grid
import random
rng=random.Random(17)
move,raster=emit_grid()
snake=emit_snake()
def step(a,fruit,target,start):
    x=bytes([target,len(a),fruit,start]+a).ljust(228,b'\0')
    status,offset,spent,event,bound,b=run(snake,x)
    assert status==0 and spent<=bound,(status,offset)
    if target==255 or target in a[:-1]:
        assert event==2
        return
    grow=target==fruit
    expected=[target]+(a if grow else a[:-1])
    if len(expected)==224:
        assert event==3
        fruit=255
    elif grow:
        assert event==1
        while start in expected:start=(start+1)%224
        fruit=start
    else:assert event==0
    assert b[:2]==[len(expected),fruit] and b[2:2+b[0]]==expected
    return expected,fruit
step([17,16,0,1],20,1,0)
step([17,16,0,1],20,16,0)
step([0],1,255,4)
path=[16*y+(15-x if y%2 else x) for y in range(14) for x in range(16)]
step(path[1:],path[0],path[0],0)
step(path[2:],path[1],path[1],1)
for i in range(5000):
    a=rng.sample(range(224),rng.randrange(2,224))
    fruit=rng.choice(sorted(set(range(224))-set(a)))
    step(a,fruit,rng.choice([255,a[-1],fruit,rng.randrange(224)]),rng.randrange(224))
print('5005 rule tests passed (including synthetic non-contiguous bodies)')
x=bytes([11,3,11,10,10,9,8]).ljust(228,b'\0')
a=run(snake,x)
print('growth',a[:5],a[5][:6])
assert run(snake,x,a[2]-1)[0]==32
assert run(snake,x,0)[4]==a[4]
assert run(snake[:-8]+b'\xff'+snake[-7:],x,0)[0]==9
print('short budget, preflight and malformed opcode checks passed')
# Legal path through every tile with controlled fruit placement.
a=path[:12][::-1]
fruit=path[12]
for i in range(12,224):
    d={1:0,16:1,-1:2,-16:3}[path[i]-a[0]]
    target=run(move,bytes([16,14,a[0],d]))[3]
    assert target==fruit==path[i]
    a,fruit=step(a,fruit,target,path[(i+1)%224])
    frame=run(raster,bytes([len(a)]+a).ljust(225,b'\0'))[5]
    assert [frame[t] for t in a]==list(range(1,len(a)+1))
assert fruit==255 and len(a)==224
print('212 consecutive legal growth turns to victory passed with controlled initial state and fruit')
