from native import run
from pathlib import Path
from itertools import product
if not __debug__:raise RuntimeError('Run without -O')
policy=Path('policy.emp').read_bytes()

def model(cur,full,delay,pause,mask,failure,cmd):
    if cmd==114:mask=0
    if failure:mask|=1<<(failure-1)
    pause ^= cmd==112
    j=4 if cmd==104 else 3
    if not pause and j!=4:
        delay=max(0,delay-1)
        ready=[not full,full,delay==0]
        choices=[i for i in range(3) if ready[i] and not (mask>>i)&1]
        if choices:
            j=min(choices,key=lambda i:(i-cur)%3)
            cur=(j+1)%3
            if j==2:delay=3
    return j,[cur,full,delay,pause,mask]

count=0;peak=0
for args in product(range(3),range(2),range(4),range(2),range(8),range(4),[0,112,114,104,102,255]):
    st,off,cost,j,w,out=run(policy,bytes(args),139)
    assert st==0 and (j,out)==model(*args) and cost<=w==139,(args,j,out,model(*args))
    peak=max(peak,cost)
    count+=1
print('policy',count,'matched; observed peak',peak,'bound',w)
for i,k in enumerate([3,2,4,2,8,4]):
    for v in range(k,256):
        data=bytearray(7);data[i]=v
        assert run(policy,data)[0]==37
print('single-field invalid state traps passed')
for name in ['source','sink','beacon']:
    p=Path(name+'.emp').read_bytes()
    n=0
    for x,y in product(range(256),range(256) if name=='sink' else [0]):
        val=x^y if name=='sink' else (x+1)%256
        st,_,cost,scalar,w,out=run(p,bytes([x,y]),9)
        assert st==0 and scalar==val and out==[val] and cost<=w<=9
        n+=1
    assert run(p,b'\x00\x00',cost-1)[0]==32
    print(name,n,'matched; bound',w,'staged output discarded on short budget')

import re, subprocess as sp
code=sp.check_output(['objdump','-d','--no-show-raw-insn','rook.elf'],text=True)
ins=[line.split(':',1)[1].strip() for line in code.splitlines() if re.match(r'^\s*[0-9a-f]+:',line)]
assert not re.search(r'%(?:[xyz]mm\d+|mm\d+|st\b)',code)
sites=[i for i,s in enumerate(ins) if re.search(r'call\s+\w+ <(?:emp|acr)_run>',s)]
assert len(sites)==1
i=sites[0]
assert 'cli' in ins[i-4:i] and ins[i+1]=='sti'
print('No vector or x87 registers found in objdump. Engine call site:')
print('\n'.join(ins[i-3:i+2]))
bad=sp.run(['python3','-O','native.py'],capture_output=True)
assert bad.returncode and b'ABI checks require assertions' in bad.stderr
print('Standalone optimized native.py refused as intended')
print('policy cells',len(policy[16:])//8,'constant loads',policy[16::8].count(1))
