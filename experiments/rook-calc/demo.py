"""Capture QEMU VGA directly and verify the answers over its serial console."""
from vm import guest,Path,sp,tempfile,time
with guest('demo',Path('Rook.img').read_bytes()) as (wait,key,cmd,trace), tempfile.TemporaryDirectory() as d:
    path=Path(d)
    frames=0
    def hold(n):
        global frames
        for _ in range(n):
            cmd('screendump',filename=str(path/f'{frames:04}.ppm'))
            frames+=1
            time.sleep(.1)
    def send(s,expect,stay):
        mark=len(trace)
        for c in s:
            key(c)
            hold(2)
        wait(lambda b:expect.encode() in b[mark:])
        hold(stay)
    hold(8)
    send('c','Choose a two-digit',23)
    send('17','builder',19)
    send('13\r','Start   >',23)
    send('2\r3\r4\r','Result = 20\n',20)
    send('h','Choose a two-digit',6)
    send('16','Ordered formulas',19)
    send('1','x+y*z',10)
    send('2\r3\r4\r','Result = 14\n',19)
    send('h','Choose a two-digit',6)
    send('06','Complex arithmetic',17)
    send('2','ReZ ImZ ReW ImW',16)
    send('3\r4\r1\r-2\r','Imag = -2\n',25)
    send('h','Choose a two-digit',6)
    send('08','Equations',14)
    send('1','Quadratic',12)
    send('1\r2\r5\r','Im2 = -2\n',28)
    cmd('stop')
    sp.run(['ffmpeg','-loglevel','error','-y','-framerate','10','-i',str(path/'%04d.ppm'),
            '-vf','scale=1440:800:flags=neighbor','-c:v','libx264','-threads','2','-crf','12',
            '-pix_fmt','yuv420p','-movflags','+faststart','Rook-Scientific.mp4'],check=True)
    print(frames,'VGA frames. Verified all four guest answers.')
