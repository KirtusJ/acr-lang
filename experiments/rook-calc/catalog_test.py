from vm import *
from vectors import cases
from catalog import tools
import math
image=Path('Rook.img').read_bytes()
def check_reply(out,expected,labels):
    got=[]
    for label in labels.split():
        matches=re.findall(rb'^   '+re.escape(label.encode())+rb' = ([^ \n]+)',out,re.M)
        assert len(matches)==1,(label,matches)
        got.extend(matches)
    assert len(got)==len(expected),(got,expected,bytes(out[-320:]))
    for a,b in zip(got,expected):
        if isinstance(b,str):assert a.decode()==b
        else:assert math.isclose(float(a),b,abs_tol=2e-8,rel_tol=2e-10),(a,b)
with guest('catalog',image) as (wait,key,cmd,trace):
    key('c')
    wait(lambda b:b'Choose a two-digit' in b)
    assert len(cases)==len(tools)==160
    for i,(args,expected) in enumerate(cases):
        mark=len(trace)
        key(f'{i+10:03}'+args.replace(' ','\r')+'\r')
        wait(lambda b:b'R repeat' in b[mark:],3)
        result=trace[mark:]
        assert tools[i][0].encode() in result,i
        try:check_reply(result,expected,tools[i][2])
        except AssertionError as err:raise AssertionError((i,tools[i],err)) from err
        if i!=159:
            mark=len(trace)
            key('h')
            wait(lambda b:b'Choose a two-digit' in b[mark:])
    print('160 guest menu routes matched reference vectors')
