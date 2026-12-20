from vm import *
image=Path('Rook.img').read_bytes()
def send(s,expect):
    mark=len(trace)
    key(s)
    wait(lambda t:expect.encode() in t[mark:],5)
def home():send('h','Choose a two-digit')
for board in ('pc','q35'):
    with guest('guided-'+board,image,board) as (wait,key,cmd,trace):
        wait(lambda t:len(rows(t))>=3)
        send('c','Choose a two-digit')
        before=rows(trace)[-1][7]
        send('1713\r','Start   >')
        assert b'add  value 2' in trace and b'multiply by  value 3' in trace
        send('2\r3\r4\r','Result = 20\n')
        send('s','Saved')
        home()
        send('1612\r3\r4\r','Result = 14\n')
        home()
        send('013a\r0\r','Zero divisor')
        home()
        send('010a\rm\r','Result = 34\n')
        home()
        send('010'+'0'*32+'8\x08\r','2/2')
        send('1\r','Result = 1\n')
        home()
        send('010'+'9'*23+'!\r','Invalid numeric field')
        send('2\r3\r','Result = 5\n')
        home()
        send('0623\r4\r1\r-2\r','Imag = -2\n')
        assert b'Real = 11\n' in trace
        home()
        send('d','RAD')
        send('041p\r','Result = -1\n')
        home()
        send('d','DEG')
        send('012','Input order')
        # Extended keys, shift makes and breaks must not type a spurious byte.
        mark=len(trace)
        for k in ['left','right','delete','ctrl_r','shift','6','kp_enter','7','ret']:
            cmd('send-key',keys=[dict(type='qcode',data=k)],**{'hold-time':25})
            time.sleep(.11)
        wait(lambda b:b'Result = 42\n' in b[mark:])
        assert b'?' not in trace[mark:]
        home()
        send('\x1b','QM PS\n')
        wait(lambda t:len(rows(t))>=6)
        assert (rows(trace)[-1][7]-before)%256>=4
        print(board,'ordered sequence, precedence, editing, rollback, complex, angles, E0 and heartbeat passed')
def mutate(file,needle,index,replacement):
    raw=Path(file+'.emp').read_bytes()
    assert raw.count(needle)==image.count(raw)==1
    changed=bytearray(raw)
    changed[raw.index(needle)+index]=replacement
    return image.replace(raw,bytes(changed))
bad=mutate('exact',bytes([18,4,1,2,0,0,0,0]),0,16)
with guest('science-mutant',bad) as (wait,key,cmd,trace):
    send('c0126\r7\r','Result = 13\n')
    print('Exact MUL -> ADD mutation returns 13 instead of 42')
bad=mutate('exact',bytes([1,6,0,0,48,0,0,0]),4,8)
with guest('digits-mutant',bad) as (wait,key,cmd,trace):
    send('c02040\r2\r','Result = 42\n')
    home()
    send('0126\r7\r','Bad digit reply')
    home()
    send('020a\r1\r','Result = 43\n')
    print('Control-character reply rejected, old answer retained')
