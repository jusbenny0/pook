import sys, io, json, gc, shutil, threading, weakref, csv, warnings
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.client import HTTPConnection
from urllib.request import urlopen, Request
from urllib.error import HTTPError
import pook, socket, faulthandler, time
socket.setdefaulttimeout(5); faulthandler.dump_traceback_later(200)
T=time.time()
warnings.simplefilter("ignore")
B = b'one\ntwo\nthree'
CASES = {  # path: status, body, chunked
 '/text': (200, B, False), '/json': (200, b'{"a": [1, 2]}', False), '/bin': (200, bytes(range(256))*300, False),
 '/empty': (200, None, False), '/204': (204, None, False), '/chunked': (200, B, True), '/404': (404, B, False), '/304':(304,None,False),
}
class H(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    disable_nagle_algorithm = True
    wbufsize = -1
    def log_message(self,*a): pass
    def do_GET(self):
        s,b,c = CASES[self.path]; b = b or b''
        self.send_response(s)
        if c: self.send_header('Transfer-Encoding','chunked')
        elif s not in (204,304): self.send_header('Content-Length', str(len(b)))
        self.end_headers()
        if self.command=='HEAD': return
        if c:
            for i in range(0,len(b),5): p=b[i:i+5]; self.wfile.write(b'%x\r\n%s\r\n'%(len(p),p))
            self.wfile.write(b'0\r\n\r\n')
        elif s not in (204,304): self.wfile.write(b)
    do_HEAD = do_GET
srv = ThreadingHTTPServer(('127.0.0.1',0),H); threading.Thread(target=srv.serve_forever,daemon=True).start()
port = srv.server_address[1]
def readinto(r):
    b=bytearray(5); n=r.readinto(b); return n,bytes(b)
def readinto1(r):
    b=bytearray(5); n=r.readinto1(b); return n,bytes(b)
def withs(r):
    with r as x: a=x.read(3)
    return a, r.closed, r.isclosed()
def after(m):
    def f(r):
        r.read(3); r.close()
        return getattr(r,m)()
    return f
def loop(r):
    out=[]
    while not r.isclosed() and len(out)<50: out.append(r.read(5))
    return b''.join(out)
def tw(r):
    t=io.TextIOWrapper(r,encoding='latin-1'); return t.readline(), t.read()
def cp(r): o=io.BytesIO(); shutil.copyfileobj(r,o); return o.getvalue()
def closed(r):
    a=r.isclosed(); r.read(); b=r.isclosed(); r.close(); return a,b,r.closed
OPS = {
 'read': lambda r:r.read(), 'read(5)x4': lambda r:[r.read(5) for _ in range(4)], 'read(0)':lambda r:(r.read(0),r.read(2)),
 'read(-1)':lambda r:r.read(-1),'read(None)':lambda r:r.read(None),'read(amt=5)':lambda r:r.read(amt=5),
 'read x2':lambda r:(r.read(),r.read()), 'read1(5)':lambda r:(r.read1(5),r.read()),'read1()+read':lambda r:r.read1()+r.read(),'read1(n=5)':lambda r:len(r.read1(n=5))>0,
 'readinto':readinto,'readinto1':readinto1,'readline':lambda r:(r.readline(),r.read()),'readline(2)':lambda r:r.readline(2),'readline(limit=2)':lambda r:r.readline(limit=2),
 'readlines':lambda r:r.readlines(),'readlines(4)':lambda r:r.readlines(4),'iter':list,'peek':lambda r:(len(r.peek(1))>0,r.read()),
 'TextIOWrapper':tw,'BufferedReader':lambda r:io.BufferedReader(r).read(),'copyfileobj':cp,'json.load':lambda r:json.load(r),
 'csv':lambda r:list(csv.reader(io.TextIOWrapper(r,encoding='latin-1')) ) , 'with':withs,'isclosed':closed,'loop isclosed':loop,
 'read after close':after('read'),'readline after close':after('readline'),'readable':lambda r:r.readable(),
 'length':lambda r:(r.length, r.read(2), r.length),
}
import inspect
if 'def read():' in inspect.getsource(__import__('pook.interceptors.http',fromlist=['x'])): OPS.pop('BufferedReader')  # endless loop on base
def ev(f):
    try: return repr(f())
    except HTTPError as e: return 'HTTPError'
    except Exception as e: return f'{type(e).__name__}: {str(e)[:90]}'
def short(s): return s if len(s)<110 else s[:60]+f'..#{hash(s)%9999}/{len(s)}'
def get(path,method):
    try: return urlopen(Request(f'http://127.0.0.1:{port}{path}',method=method))
    except HTTPError as e: return e
def conn(path,method):
    c=HTTPConnection('127.0.0.1',port); c.request(method,path); return c.getresponse()
ref={}
for op,name in [(get,'urlopen'),(conn,'conn')]:
  for p in CASES:
    for m in ('GET','HEAD'):
      for k,f in OPS.items(): ref[name,p,m,k]=ev(lambda: f(op(p,m)))
print('REF done',time.time()-T, [k for k,v in ref.items() if 'timed out' in v][:10])
bad=0; n=0; per={}
for op,name in [(get,'urlopen'),(conn,'conn')]:
  for p,(s,b,c) in CASES.items():
    for m in ('GET','HEAD'):
      for k,f in OPS.items():
        with pook.use():
          r=getattr(pook,m.lower())(f'http://127.0.0.1:{port}{p}').reply(s)
          if b is not None: r.body(b,chunked=c)
          got=ev(lambda: f(op(p,m)))
        n+=1
        if got!=ref[name,p,m,k]:
          bad+=1; per.setdefault((m,k),[]).append((name+p,short(ref[name,p,m,k]),short(got)))
print('MATRIX',n,'differs from real',bad)
for (m,k),v in per.items(): print('DIFF',m,k,f'x{len(v)}',' '.join(sorted({x[0] for x in v}))[:120],'| real',v[0][1],'| mock',v[0][2])
print('--- list and odd bodies')
for lab,mk in {'list str':lambda:['ab','cd'],'list bytes':lambda:[b'ab',b'cd'],'mixed':lambda:['ab',b'cd'],'bytearray items':lambda:[bytearray(b'ab')],'[]':lambda:[],'[None]':lambda:[None],'[1]':lambda:[1],'bytearray':lambda:bytearray(b'abcd'),'memoryview':lambda:memoryview(b'abcd'),'dict':lambda:{'a':1},'tuple':lambda:('ab','cd'),'int':lambda:5}.items():
  for ch in (False,True):
    def go():
      with pook.use():
        pook.get('http://x.com').times(2).reply(200).body(mk(),chunked=ch)
        r=urlopen('http://x.com'); a=(r.length,r.headers.get('Content-Length'),r.read())
        r=urlopen('http://x.com'); return a, r.read()
    print('BODY',lab,'chunked' if ch else '',ev(go))
print('--- repeats, libs, gc')
def times():
  with pook.use():
    pook.get('http://x.com').persist().reply(200).body('hello')
    a=urlopen('http://x.com'); b=urlopen('http://x.com'); return a.read(2),b.read(),a.read(),urlopen('http://x.com').read()
print('PERSIST',ev(times))
def cyc():
  gc.collect(); gc.disable()
  try:
    with pook.use():
      pook.get('http://x.com').persist().reply(200).body('hello')
      r=urlopen('http://x.com'); r.read(); w=weakref.ref(r); del r
      return 'freed without gc', w() is None
  finally: gc.enable()
print('GC',ev(cyc))
def lib(name,f):
  def go():
    with pook.use():
      pook.get('http://x.com/').persist().reply(200).body('hello')
      return f(__import__(name))
  print('LIB',name,ev(go))
lib('requests',lambda q:(q.get('http://x.com/').content,b''.join(q.get('http://x.com/',stream=True).iter_content(2))))
lib('urllib3',lambda q:(q.PoolManager().request('GET','http://x.com/').data))
lib('httplib2',lambda q:q.Http().request('http://x.com/')[1])
def s3(b):
  from botocore.config import Config
  c=b.client('s3',region_name='us-east-1',aws_access_key_id='a',aws_secret_access_key='b',config=Config(retries={'max_attempts':0}))
  pook.get(pook.regex('.*amazonaws.*')).reply(200).body('hello'); return c.get_object(Bucket='bb',Key='k')['Body'].read(2)
lib('boto3',s3)
