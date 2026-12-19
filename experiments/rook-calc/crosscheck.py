"""Reproduce the prior binary's mixed-error precedence before comparing RC-02."""
from native import run
from pathlib import Path
from hashlib import sha256
if not __debug__:raise RuntimeError("Assertions required")
p=Path('evidence/rc01.emp').read_bytes()
assert sha256(p).hexdigest()=='64a489624ab731d780a2b275623177f6f2928800f3e8b30e3e2a5669fcc92c23'
def old(expr,pad=0):
    return run(p,(bytes(8)+bytes([len(expr)])+expr).ljust(56,bytes([pad])))
for op in (b'.',b' '):
    assert old(b'1'+op+b'9'*21)[0]==33
    assert old(b'1'+op+b'2')[0]==37
assert old(b'6*7')==old(b'6*7',255)
assert [k for k in range(256) if old(bytes([55,k,50]))[0]==0]==list(b'%*+-/')
print('RC-01 control reproduced mixed-error precedence, 256 middle bytes and stale tail')
