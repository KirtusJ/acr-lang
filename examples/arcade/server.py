"""Local x86-64 host. Only the three bundled images are executable."""
import json
from pathlib import Path
from http.server import BaseHTTPRequestHandler,HTTPServer
from native import run
images={k:Path(k+'.emp').read_bytes() for k in ('move','raster','snake')}
class Handler(BaseHTTPRequestHandler):
    def answer(self,b,mime):
        self.send_response(200)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(b)))
        self.send_header('Cache-Control','no-store')
        self.end_headers()
        self.wfile.write(b)
    def do_GET(self):
        if self.path!='/':return self.send_error(404)
        self.answer(Path('EmperorSnake.html').read_bytes().replace(b'const native=false',b'const native=true'),'text/html; charset=utf-8')
    def do_POST(self):
        if self.path!='/tick' or self.headers.get('Origin')!='http://127.0.0.1:8765':return self.send_error(403)
        try:
            n=int(self.headers['Content-Length'])
            if not 0<n<=2048:raise ValueError()
            a,fruit,d,start=json.loads(self.rfile.read(n))
            if not isinstance(a,list) or not 1<=len(a)<=223 or len(set(a))!=len(a) or fruit in a:raise ValueError()
            if any(type(i)!=int or not 0<=i<224 for i in a+[fruit,start,d]) or d>3:raise ValueError()
            def call(k,data,length):
                status,off,steps,v,w,b=run(images[k],bytes(data).ljust(length,b'\0'))
                if status:raise ValueError()
                return v,b
            t,_=call('move',[16,14,a[0],d],4)
            event,b=call('snake',[t,len(a),fruit,start]+a,228)
            if event!=2:a,fruit=b[2:2+b[0]],b[1]
            _,pixels=call('raster',[len(a)]+a,225)
            self.answer(json.dumps([event,a,fruit,pixels]).encode(),'application/json')
        except (ValueError,TypeError,OverflowError):self.send_error(400)
if __name__=='__main__':
    print('Open http://127.0.0.1:8765/ in a browser. Ctrl+C stops the game server.',flush=True)
    HTTPServer(('127.0.0.1',8765),Handler).serve_forever()
