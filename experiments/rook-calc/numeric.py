"""Extra tests of the floating paths in a running guest, covering noninteger inputs."""
from vm import *
from catalog import tools
import cmath,math,random
from statistics import NormalDist
rng=random.Random(617)
N=0
peak=0
def check(id,args,expected):
    global N,peak
    mark=len(trace)
    key(f'{id+10:03}'+''.join(str(x)+'\r' for x in args))
    wait(lambda t:b'R repeat' in t[mark:],4)
    reply=trace[mark:]
    if expected is None:assert b'Answer unchanged' in reply,reply[-320:]
    else:
        if isinstance(expected,complex):expected=(expected.real,expected.imag)
        if not isinstance(expected,tuple):expected=(expected,)
        names=tools[id][2].split()
        assert len(names)==len(expected)
        for label,value in zip(names,expected):
            match=re.search(rb'^   '+label.encode()+rb' = (\S+)',reply,re.M)
            assert match,(id,args,reply[-350:])
            got=float(match[1])
            diff=abs(got-value)/max(1,abs(value))
            peak=max(peak,diff)
            assert diff<=2e-8,(id,args,got,value)
    N+=1
    mark=len(trace)
    key('h')
    wait(lambda t:b'Choose a two-digit' in t[mark:])
with guest('numeric',Path('Rook.img').read_bytes()) as (wait,key,cmd,trace):
    key('c')
    wait(lambda t:b'Choose a two-digit' in t)
    for _ in range(25):
        a,b,c,d=[rng.randrange(-300,301)/100 for _ in range(4)]
        z,w=complex(a,b),complex(c,d)
        for id,value in enumerate((z+w,z-w,z*w,z/w),50):check(id,[a,b,c,d],value)
        check(62,[a,b,c,d],z**w)
        for id,fn in [(61,cmath.sqrt),(63,cmath.exp),(64,cmath.log),(65,cmath.sin),
                      (66,cmath.cos),(67,cmath.tan),(68,cmath.sinh),(69,cmath.cosh)]:
            check(id,[a,b],fn(z))
        for id,fn in [(30,math.sin),(31,math.cos),(32,math.tan)]:
            check(id,[a*100],fn(math.radians(a*100)))
        check(23,[abs(b)+1,c],(abs(b)+1)**c)
        check(116,[a,0,1],NormalDist().cdf(a))
        check(42,[a],math.tanh(a))
        check(121,[a,b,c,d,2],12*a+4*b+c)
    for id,args in [(13,[2,0]),(21,[-1]),(25,[0]),(27,[2,1]),(32,[90]),(33,[2]),
                    (53,[2,3,0,0]),(57,[0,0]),(64,[0,0]),(71,[0,1,1]),(81,[1,2,2,4]),
                    (91,[0,0,0]),(108,[2,1,4,1,6]),(110,[70]),(112,[3,4]),
                    (116,[1,0,0]),(124,[1,0,0,1,2,3]),(143,[102]),(149,[1,0])]:
        check(id,args,None)
    check(64,[-1,0],complex(0,math.pi))
    check(61,[-4,0],2j)
    check(61,[3,-4],2-1j)
    check(143,['1'*32],4294967295)
    check(3,[8,3],2)
    check(13,[8,3],8/3)
    print(N,'numeric guest cases passed; largest abs(error)/max(1,abs(reference))',format(peak,'.4g'))
