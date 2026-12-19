from native import run
from pathlib import Path
import struct, random, math, operator, itertools
if not __debug__:raise RuntimeError('Assertions required')
def image(name):return Path(name+'.emp').read_bytes()
number,exact,guide,sequence=map(image,['number','exact','guide','sequence'])
boot=Path('boot.bin').read_bytes()
payload=Path('payload.bin').read_bytes()
disk=Path('Rook.img').read_bytes()
assert disk==(boot+payload).ljust(65536,b'\0') and len(boot)==512
# Decode the actual disk address packets, not the source.
first=struct.pack('<BBHHHQ',16,0,64,0x8000,0,1)
second=struct.pack('<BBHHHQ',16,0,63,0,0x1000,65)
assert boot.count(first+second)==1
ram=bytearray(0x20000)
for pos in (boot.index(first),boot.index(second)):
    _,_,count,off,seg,lba=struct.unpack_from('<BBHHHQ',boot,pos)
    addr=seg*16+off
    ram[addr:addr+count*512]=disk[lba*512:(lba+count)*512]
assert ram[0x8000:0x8000+len(payload)]==payload
print('Two BIOS packets reconstruct the linked payload across the 64 KiB boundary')
for p,n,w in [(number,33,913),(exact,17,1544),(guide,4,36),(sequence,9,416)]:
    assert run(p,bytes(n),0)[4]==w and disk.count(p)==1
def field(s,pad=255):
    return run(number,(bytes([len(s)])+s).ljust(33,bytes([pad])),913)
for s in (b'0',b'3.14',b'-.08',b'18446744073709551615'):
    assert field(s)==field(s,0)==field(s,73)
for c in range(256):
    got=field(b'6'+bytes([c])+b'7')
    assert (got[0]==0)==(48<=c<=57 or c==46),(c,got)
for bad in [b'1 '+b'9'*21,b'9'*24+b'!',b'1.2.3',b'.',b'-',b'+',b'a',b'']:
    assert field(bad)[0]==37
assert field(b'1.'+b'9'*21)[0]==33 # decimal point is now valid syntax
assert field(b'-0.012')[3:]==(12,913,[1,3])
assert run(number,bytes([33])+bytes(32))[0]==38
print('Numeric field syntax, diagnostic order, 256 middle bytes and stale tails passed')
rng=random.Random(195)
M=2**64-1
functions=[operator.add,operator.sub,operator.mul,operator.floordiv,operator.mod,
           math.gcd,math.lcm,operator.and_,operator.or_,operator.xor]
for i,fn in enumerate(functions):
    edges=[0,1,2,9,2**32,2**63,M-1,M]
    for x,y in list(itertools.product(edges,repeat=2))+[(rng.getrandbits(64),rng.getrandbits(64)) for _ in range(500)]:
        try:z=fn(x,y);err=0 if 0<=z<=M else 33
        except ZeroDivisionError:err=34
        data=struct.pack('<BQQ',i,x,y)
        status,_,cost,value,bound,out=run(exact,data,1544)
        assert status==err and cost<=bound,(i,x,y,status,err)
        if not err:assert value==z and bytes(out)==f'{z:020}'.encode()
data=struct.pack('<BQQ',2,6,7)
steps=run(exact,data)[2]
for k in range(steps):assert run(exact,data,k)[0]==32
print('5640 exact arithmetic cases and',steps,'budget cuts passed')
for g,t in itertools.product(range(1,18),range(10)):
    for a in (1,2,9,20):
        for d in range(a+1):
            s,_,_,key,_,out=run(guide,bytes([g,t,a,d]),36)
            assert not s and key==(g-1)*10+t and out==[0 if a==d else d+1]
for bad in [[0,1,2,0],[18,0,1,0],[2,10,1,0],[1,1,0,0],[2,3,21,0],[1,1,1,2]]:
    assert run(guide,bytes(bad))[0]==37
for k in range(1,9):
    data=bytes([k])+b'12345678'[:k]
    result=run(sequence,data.ljust(9,b'\xff'),416)
    assert result[0]==0 and result[3]==k and result[5][:k]==[10,11,12,13,23,24,16,37][:k]
for k in range(256):
    assert (run(sequence,bytes([1,k])+bytes(7))[0]==0)==(49<=k<=56)
print('Guide transitions, invalid counts, all sequence tokens and 1..8 step lengths passed')
