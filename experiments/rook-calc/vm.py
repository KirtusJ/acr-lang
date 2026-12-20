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
        if name in ('wrap','catalog','numeric','science-mutant','digits-mutant'):args+=['-icount','shift=4,sleep=off']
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

