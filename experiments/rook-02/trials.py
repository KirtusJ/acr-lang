"""Black-box boots on disposable media. Never open a host disk."""
import json, os, subprocess as sp, tempfile, time, select, re
from pathlib import Path
from contextlib import contextmanager
if not __debug__:raise RuntimeError('Run without -O')
q=os.environ.get('QEMU','qemu-system-x86_64')
log=Path('replay');log.mkdir(exist_ok=True)
pattern=re.compile(rb'^(?:[0-9A-F]{2} ){10}$',re.M)
def rows(b):
    return [[int(s,16) for s in line.split()] for line in pattern.findall(b)]
@contextmanager
def guest(name,img,board='pc'):
    with tempfile.TemporaryDirectory() as d:
        disk=Path(d)/'test.img';disk.write_bytes(img.ljust(1048576,b'\0') if board=='q35' else img)
        sock=d+'/mon'
        for ext in ('.in','.out'):os.mkfifo(sock+ext)
        args=[q,'-machine',board+',accel=tcg','-cpu','qemu64','-m','16M','-smp','1','-nic','none',
              '-no-reboot','-no-shutdown','-display','none','-serial','stdio','-drive',
              'file='+str(disk)+',format=raw,if=ide,snapshot=on','-qmp','pipe:'+sock]
        if name=='wrap':args+=['-icount','shift=4,sleep=off']
        p=sp.Popen(args,stdin=sp.PIPE,stdout=sp.PIPE)
        trace=bytearray()
        def wait(predicate,limit=6):
            stop=time.monotonic()+limit
            while not predicate(trace):
                if p.poll() is not None:raise RuntimeError('early exit')
                if time.monotonic()>stop:raise TimeoutError(bytes(trace[-300:]))
                if select.select([p.stdout],[],[],.03)[0]:
                    trace.extend(os.read(p.stdout.fileno(),4096))
            return rows(trace)
        def key(k):
            p.stdin.write(k.encode());p.stdin.flush()
        try:
            wait(lambda b:b'QM PS\n' in b)
            assert b"ROOK 02" in trace
            with open(sock+'.in','wb',buffering=0) as writer, open(sock+'.out','rb',buffering=0) as stream:
                def receive():
                    if not select.select([stream],[],[],3)[0]:raise TimeoutError('QMP')
                    return json.loads(stream.readline())
                assert 'QMP' in receive()
                def cmd(c,**kwargs):
                    writer.write((json.dumps(dict(execute=c,arguments=kwargs))+'\n').encode())
                    while True:
                        answer=receive()
                        if 'event' not in answer:break
                    assert 'return' in answer,answer
                cmd('qmp_capabilities')
                yield wait,key,cmd,trace
                stream.close()
        finally:
            p.terminate();p.wait(timeout=3)
            (log/(name+'.txt')).write_bytes(bytes(trace).replace(b' \n',b'\n'))

image=Path('Rook.img').read_bytes()
assert len(image)==8192 and image[510:512]==b'\x55\xaa'
for board in ('pc','q35'):
    with guest(board,image,board) as (wait,key,cmd,trace):
        def until(test):return wait(lambda b:rows(b) and test(rows(b)[-1]))
        start=wait(lambda b:len(rows(b))>=6)
        assert [a[1] for a in start[:6]]==[0,1,2]*2
        assert start[5][3:8]==[0,0,2,3,2]
        key('f')
        bad=wait(lambda b:any(a[2] for a in rows(b)))
        i=next(i for i,a in enumerate(bad) if a[2])
        assert bad[i][1:3]==[0,32] and bad[i][3:8]==bad[i-1][3:8]
        x=wait(lambda b:len(rows(b))>=i+9)
        assert all(a[8]==1 and a[1] in (2,3) and a[3:7]==bad[i][3:7] for a in x[i+1:])
        assert x[-1][7]>=bad[i][7]+2
        # Pause through the emulated keyboard, resume through COM1.
        cmd('send-key',keys=[dict(type='qcode',data='p')])
        x=until(lambda a:a[9]==1)
        y=wait(lambda b:len(rows(b))>=len(x)+3)
        assert all(a[1:]==x[-1][1:] for a in y[len(x):])
        key('p');until(lambda a:a[9]==0)
        key('r');until(lambda a:a[8]==0 and a[1]==0 and a[3]==1)
        final=until(lambda a:a[1]==1 and a[3]==0)
        assert final[-1][5]==bad[i][5]+1 and final[-1][6]==bad[i][6]^final[-1][5]
        key('h');end=wait(lambda b:b'HALTED' in b)
        assert end[-1][1]==4
        print(board,'dispatch, starvation, quarantine, heartbeat, PS/2 pause, serial resume, recovery and halt passed')
with guest('masked',Path('masked.img').read_bytes()) as (wait,key,cmd,b):
    t=time.monotonic();wait(lambda _:time.monotonic()-t>.65)
    assert not rows(b) and b'STOP' not in b
    print('IRQ0 masked: header and zero dispatches observed over 650 ms')
pol=Path('policy.emp').read_bytes()
assert image.count(pol)==1
offset=image.index(pol)
corrupt=bytearray(image);corrupt[offset+16]=255
with guest('invalid',corrupt) as (wait,key,cmd,b):
    assert not wait(lambda b:b'POLICY STOP 09' in b)
    print('invalid policy: status 9, stopped before dispatch')
# Alter only the count used by the scheduler loop, retaining a legal image.
needle=bytes.fromhex('010a000003000000')
assert pol.count(needle)==1
wrong=bytearray(image);wrong[offset+pol.index(needle)+4]=0
with guest('idle',wrong) as (wait,key,cmd,b):
    x=wait(lambda b:len(rows(b))>=6)
    assert all(a[1:]==[3]+[0]*8 for a in x)
    print('valid policy with zero scan count: all idle for six ticks')
with guest('wrap',image) as (wait,key,cmd,b):
    x=wait(lambda t:t.count(b'\n')>=784,8)
    tx=rx=hb=msg=full=0
    for i,a in enumerate(x[:780]):
        j=i%3
        if j==0:
            tx=(tx+1)%256
            msg=tx
            full=1
        elif j==1:
            rx^=msg
            msg=full=0
        else:hb=(hb+1)%256
        assert a[1:]==[j,0,full,msg,tx,rx,hb,0,0],(i,a)
    print('780 uninterrupted dispatches matched across counter rollover, including a valid zero message')

# Change only RETURN's operand. r7 is one, r8 zero. The counter increments
# immediately before the actual job call, including a job that later traps.
assert pol[-8:]==bytes([0,9,0,0,0,0,0,0])
for name,reg,expected in [('empty-sink',7,0),('full-source',8,1)]:
    changed=bytearray(image)
    changed[offset+len(pol)-7]=reg
    with guest(name,changed) as (wait,key,cmd,b):
        seen=wait(lambda b:b'CONTRACT STOP entries ' in b and b.endswith(b'\n'))
        assert len(seen)==expected and b.endswith(f'entries {expected:02X} \n'.encode())
        if expected:
            assert seen[0][1:]==[0,0,1,1,1,0,0,0,0]
        print(name,'veto with',expected,'prior entries, zero offending entries')

# Let the policy erase the exclusion it owes after a real short-budget job.
assert pol[-16:-13]==bytes([0x44,4,15])
changed=bytearray(image)
changed[offset+len(pol)-15]=8
with guest('mask-lie',changed) as (wait,key,cmd,b):
    wait(lambda t:len(rows(t))>=3)
    key('f')
    seen=wait(lambda t:b'CONTRACT STOP entries ' in t and t.endswith(b'\n'))
    assert seen[-1][1:3]==[0,32] and b.endswith(f'entries {len(seen):02X} \n'.encode())
    print('false quarantine report vetoed before any further job entry')

with guest('dirty',Path('dirty.img').read_bytes()) as (wait,key,cmd,b):
    wait(lambda t:len(rows(t))>=3)
    key('f')
    seen=wait(lambda t:b'LEAK STOP 20 ' in t)
    assert all(a[2]==0 for a in seen)
    print('synthetic dirty output[255] after real trap caused LEAK STOP 20')

# Preserve the small-disk counterexample when present. Other firmware may boot.
args=[q,'-machine','q35,accel=tcg','-cpu','qemu64','-m','16M','-nic','none',
      '-monitor','none','-no-reboot','-nographic','-drive','file=Rook.img,format=raw,if=ide,snapshot=on']
with sp.Popen(args,stdout=sp.PIPE,stderr=sp.DEVNULL) as proc:
    try:
        capture=proc.communicate(timeout=2)[0]
    except sp.TimeoutExpired:
        proc.terminate()
        capture=proc.communicate(timeout=3)[0]
capture=re.sub(rb'\x1b(?:c|\[[?0-9;]*[a-zA-Z])',b'',capture).replace(b'\r',b'')
(log/'q35-small.txt').write_bytes(capture)
assert b'could not read the boot disk' in capture or b'ROOK 02' in capture,capture[:300]
print('Q35 8 KiB disk:', 'reached kernel' if b'ROOK 02' in capture else 'firmware rejected disk')
