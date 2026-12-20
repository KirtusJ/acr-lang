if not __debug__: raise RuntimeError("ABI checks require assertions")
import ctypes as c, struct
invoke=c.CDLL('./emperor.so').invoke
invoke.argtypes=[c.c_void_p]
invoke.restype=None
def run(image,data=b'',budget=1048576):
    if len(image)>8208 or len(data)>256: raise ValueError()
    b=c.create_string_buffer(16384)
    assert c.addressof(b)%16==0
    struct.pack_into('<III',b,496,len(image),len(data),budget)
    b[512:512+len(data)]=data
    b[1024:1024+len(image)]=image
    before=b[288:10240]
    invoke(b)
    assert before==b[288:10240] and not any(b[10240:])
    status,offset,steps,size,value,bound=struct.unpack_from('<IIIIQI',b)
    if status: assert size==value==0 and not any(b[32:288])
    return status,offset,steps,value,bound,list(b[32:32+size])
if __name__=='__main__':
    a=bytes.fromhex('a743521a010000000200000000000000010000002a0000000000000000000000')
    print(run(a),run(a,budget=1))
