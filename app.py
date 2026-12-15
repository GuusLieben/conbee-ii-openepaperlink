import asyncio,json,os,time,threading,sqlite3,io,logging
from collections import deque
from contextlib import asynccontextmanager
from fastapi import FastAPI,UploadFile,File,HTTPException,Form,WebSocket,WebSocketDisconnect
from fastapi.responses import HTMLResponse,Response
from fastapi import Request
from starlette.datastructures import UploadFile as MultipartFile
from PIL import Image
from radio import Radio,unpack
from protocol import *
logging.basicConfig(level=logging.INFO);log=logging.getLogger('oepl')
DB=os.getenv('OEPL_DB','oepl.db');CHANNEL=int(os.getenv('OEPL_CHANNEL','25'));AP=os.getenv('OEPL_MAC','0200000000000001').upper()

def db():
 c=sqlite3.connect(DB,timeout=5);c.row_factory=sqlite3.Row;return c

def init():
 with db() as c:c.execute('PRAGMA journal_mode=WAL')
 with db() as c:c.executescript('''CREATE TABLE IF NOT EXISTS tags(mac TEXT PRIMARY KEY, hw INTEGER, battery INTEGER, temperature INTEGER, firmware INTEGER, rssi INTEGER,lqi INTEGER,last_seen REAL); CREATE TABLE IF NOT EXISTS jobs(mac TEXT PRIMARY KEY,data BLOB,kind INTEGER,state TEXT);''')

 with db() as c:
  c.execute("CREATE TABLE IF NOT EXISTS settings(mac TEXT PRIMARY KEY, alias TEXT DEFAULT '', interval INTEGER DEFAULT 1)")
  c.execute("CREATE TABLE IF NOT EXISTS previews(mac TEXT PRIMARY KEY, current BLOB, pending BLOB)")

class Worker:
 def __init__(self):self.stop=threading.Event();self.status='starting';self.seq=0;self.pending=None;self.queue=deque();self.ready=0;self.active=None;self.jobs={};self.jobs_lock=threading.Lock();self.intervals={};self.progress={}
 def load_jobs(self):
  with db() as c:
   self.intervals={r[0]:r[1] for r in c.execute("SELECT mac,interval FROM settings")}
   with self.jobs_lock:self.jobs={r['mac']:(r['data'],r['kind']) for r in c.execute("SELECT * FROM jobs WHERE state='pending'")}
 def tx(self,mac,kind,payload=b''):
  if self.pending:
   log.debug('TX busy: %02x to %s',kind,mac);return False
  self.seq=(self.seq+1)%256;tid=self.radio.transmit(frame(mac,AP,self.seq,kind,payload),CHANNEL);self.pending=(tid,time.monotonic(),kind,mac);return True
 def rx(self,value):
  p=parse(value)
  if not p:return
  mac,kind,b,rssi,lqi=p
  if mac==AP:return
  if kind==0xed:self.tx(mac,0xee,bytes([CHANNEL]));return
  if kind in (0xe3,0xe5):
   with self.jobs_lock:job=self.jobs.get(mac)
   sent=self.tx(mac,0xe6,availability(*job,interval=self.intervals.get(mac,1)) if job else availability(interval=self.intervals.get(mac,1)))
   log.info('Check-in %s: %s (%s)',mac,'offering image' if job else 'no update','sent' if sent else 'radio busy')
   with db() as c:
    c.execute('INSERT INTO tags(mac,rssi,lqi,last_seen) VALUES(?,?,?,?) ON CONFLICT(mac) DO UPDATE SET rssi=excluded.rssi,lqi=excluded.lqi,last_seen=excluded.last_seen',(mac,rssi,lqi,time.time()))
    if kind==0xe5 and len(b)>=9:
     _,_,_,temp,battery,hw,_,_=struct.unpack_from('<BBbbHBBB',b);fw=struct.unpack_from('<H',b,9)[0] if len(b)>=11 else None
     c.execute('UPDATE tags SET hw=?,battery=?,temperature=?,firmware=? WHERE mac=?',(hw,battery,temp,fw,mac))
   return
  if kind in (0xe4,0xe7) and len(b)>=17 and sum(b[1:17])&255==b[0]:
   with self.jobs_lock:job=self.jobs.get(mac)
   if not job or version(job[0])!=b[1:9] or job[1]!=b[10] or self.pending:
    log.warning('Block request ignored: %s block=%s job=%s busy=%s',mac,b[9],bool(job),bool(self.pending));return
   if self.queue and self.active and self.active[0]!=mac:return
   self.progress[mac]={"block":b[9]+1,"total":(len(job[0])+4095)//4096};pp=list(parts(job[0],b[9],b[11:17]));self.queue.clear();self.active=(mac,b[1:9]);self.tx(mac,0xe9,checksum(struct.pack('<H',100)));self.ready=time.monotonic()+.1;self.queue.extend((mac,0xe8,x) for x in pp);log.info('Block %s %s: %s parts',mac,b[9],len(pp))
  elif kind==0xea:
   if self.tx(mac,0xeb):
    if self.active and self.active[0]==mac:
     self.queue.clear()
     with db() as c:
      job=c.execute('SELECT data FROM jobs WHERE mac=?',(mac,)).fetchone()
      if job and version(job['data'])==self.active[1]:
       c.execute("UPDATE jobs SET state='complete' WHERE mac=?",(mac,));c.execute("UPDATE previews SET current=pending,pending=NULL WHERE mac=?",(mac,))
     with self.jobs_lock:
      cached=self.jobs.get(mac)
      if cached and version(cached[0])==self.active[1]:self.jobs.pop(mac,None)
     self.progress.pop(mac,None);log.info('Transfer complete: %s',mac)
     self.active=None
 def run(self):
  while not self.stop.is_set():
   try:
    self.radio=Radio(os.getenv('OEPL_PORT'));self.status=self.radio.start(CHANNEL);log.info(self.status)
    while not self.stop.is_set():
     r=self.radio.receive()
     if r:
      tid,p,b=r
      if tid==0 and p==0x71:self.rx(b)
      elif self.pending and tid==self.pending[0] and p==0:
       if unpack(b)[0]:log.warning('TX failed: %s',unpack(b)[0])
       elif self.pending[2]!=0xe8:log.info('TX %02x to %s OK (%.1f ms)',self.pending[2],self.pending[3],(time.monotonic()-self.pending[1])*1000)
       self.pending=None
     if self.pending and time.monotonic()-self.pending[1]>1:
      log.warning('TX timeout: %s',self.pending);self.pending=None
     if not self.pending and self.queue and time.monotonic()>=self.ready:self.tx(*self.queue.popleft())
   except Exception as e:self.status=str(e);log.exception('Radio failure');self.stop.wait(2)
   finally:
    if hasattr(self,'radio'):self.radio.close()
    self.pending=None;self.queue.clear();self.active=None

worker=Worker()
@asynccontextmanager
async def lifespan(app):
 init();worker.load_jobs();t=threading.Thread(target=worker.run,daemon=True);t.start();yield;worker.stop.set();t.join(5)
app=FastAPI(lifespan=lifespan)
@app.get('/api/status')
def status():return {'radio':worker.status,'channel':CHANNEL,'mac':AP}
@app.get('/api/tags')
def tags():
 with db() as c:return [dict(r,progress=worker.progress.get(r["mac"])) for r in c.execute("SELECT tags.*,jobs.state AS image_state,coalesce(settings.alias,'') AS alias,coalesce(settings.interval,1) AS interval FROM tags LEFT JOIN jobs USING(mac) LEFT JOIN settings USING(mac) ORDER BY mac")]
@app.post('/api/tags/{mac}/image')
async def upload(mac:str,file:UploadFile=File(...),color:bool=False,width:int|None=None,height:int|None=None,rotation:int=270):
 mac=mac.upper()
 with db() as c:tag=c.execute('SELECT * FROM tags WHERE mac=?',(mac,)).fetchone()
 if not tag:raise HTTPException(404,'Unknown tag')
 profile=PROFILES.get(tag['hw'])
 if width and height:profile=dict(width=width,height=height,rotation=rotation)
 if not profile:raise HTTPException(400,'Unknown hardware: supply width, height and rotation')
 if not all(0<x<=1024 for x in (profile['width'],profile['height'])) or profile['rotation'] not in (0,90,180,270) or (profile['height'] if profile['rotation'] in (90,270) else profile['width'])%8:raise HTTPException(400,'Invalid dimensions or rotation')
 try:
  raw=await file.read(8*1024*1024+1)
  if len(raw)>8*1024*1024:raise ValueError('File too large')
  with Image.open(io.BytesIO(raw)) as im:data,kind=encode(im,profile,color)
  preview=decode_preview(data,profile,color)
 except Exception as e:raise HTTPException(400,str(e))
 with db() as c:
  c.execute("INSERT INTO previews(mac,pending) VALUES(?,?) ON CONFLICT(mac) DO UPDATE SET pending=excluded.pending",(mac,preview))
  c.execute("INSERT INTO jobs VALUES(?,?,?,'pending') ON CONFLICT(mac) DO UPDATE SET data=excluded.data,kind=excluded.kind,state='pending'",(mac,data,kind))
 with worker.jobs_lock:worker.jobs[mac]=(data,kind)
 log.info('Queued image for %s: %s bytes, version=%s',mac,len(data),version(data).hex())
 return {'state':'pending','bytes':len(data),'version':version(data).hex()}
@app.get('/',response_class=HTMLResponse)
def index():return open(os.path.join(os.path.dirname(__file__),'index.html')).read()

@app.post('/api/tags/{mac}/settings')
def settings(mac:str,alias:str=Form(''),interval:int=Form(1)):
 mac=mac.upper()
 if not 1<=interval<=1440 or len(alias)>80:raise HTTPException(400,'Invalid settings')
 with db() as c:
  if not c.execute('SELECT 1 FROM tags WHERE mac=?',(mac,)).fetchone():raise HTTPException(404,'Unknown tag')
  c.execute('INSERT INTO settings VALUES(?,?,?) ON CONFLICT(mac) DO UPDATE SET alias=excluded.alias,interval=excluded.interval',(mac,alias,interval))
 worker.intervals[mac]=interval
 return {'alias':alias,'interval':interval}

@app.get('/api/tags/{mac}/preview/{state}')
def preview(mac:str,state:str):
 if state not in ('current','pending'):raise HTTPException(404)
 with db() as c:r=c.execute(f'SELECT {state} FROM previews WHERE mac=?',(mac.upper(),)).fetchone()
 if not r or not r[0]:raise HTTPException(404)
 return Response(r[0],media_type='image/png',headers={'Cache-Control':'no-store'})

def legacy_tag(t):
 return dict(mac=t['mac'],alias=t['alias'],hwType=t['hw'] or 0,temperature=t['temperature'],batteryMv=t['battery'],RSSI=t['rssi'],LQI=t['lqi'],lastseen=int(t['last_seen']),nextupdate=int(t['last_seen'])+60*t['interval'],pending=int(t['image_state']=='pending'),version=t['firmware'] or 0,contentMode=0,isexternal=False)
@app.get('/get_db')
def get_db(mac:str|None=None):return {'tags':[legacy_tag(t) for t in tags() if not mac or t['mac']==mac.upper()]}
@app.get('/sysinfo')
def sysinfo():return {'env':'conbee','buildversion':'0.2.0','mac':AP[-12:],'channel':CHANNEL}
@app.get("/get_wifi_config")
def get_wifi_config():
    return {
        "ssid": "",
        "pw": "",
        "ip": "",
        "mask": "",
        "gw": "",
        "dns": "",
        "appw": "",
        "apfallback": 0,
        "mac": "02:00:00:00:00:01",
        "ethernet": True,
        "eip": "",
        "emask": "",
        "egw": "",
        "edns": "",
    }
@app.get('/get_ap_config')
def ap_config():return {'alias':'PaperLink / ConBee','channel':CHANNEL,'shorten':0,'env':'conbee'}
@app.get('/tagtypes/{filename}')
def tagtype(filename:str):
 try:p=PROFILES[int(filename.removesuffix('.json'),16)]
 except (ValueError,KeyError):raise HTTPException(404)
 return {'name':p['name'],'width':p['width'],'height':p['height'],'rotatebuffer':1,'bpp':2,'colortable':[[255,255,255],[0,0,0],[255,0,0]]}
@app.post('/imgupload')
async def legacy_upload(request: Request):
    async with request.form() as form:
        mac = form.get('mac')

        log.info(
            'OEPL image upload: fields=%s',
            list(form.keys())
        )

        if not isinstance(mac, str) or not mac:
            raise HTTPException(400, 'Missing MAC address')

        uploaded = next(
            (
                value for value in form.values()
                if isinstance(value, MultipartFile)
            ),
            None
        )

        if uploaded is None:
            raise HTTPException(400, 'No image provided')

        await upload(mac, uploaded, True, None, None, 270)

        return Response('OK', media_type='text/plain')
@app.get('/current/{mac}.raw')
def legacy_raw(mac:str):
 with db() as c:r=c.execute("SELECT data FROM jobs WHERE mac=? AND state='complete'",(mac.upper(),)).fetchone()
 if not r:raise HTTPException(404)
 return Response(r[0],media_type='application/octet-stream')
@app.websocket('/ws')
async def websocket(ws:WebSocket):
 await ws.accept();previous={}
 try:
  while True:
   for t in await asyncio.to_thread(tags):
    item=legacy_tag(t);mac=t['mac']
    if previous.get(mac)!=item:await ws.send_json({'tags':[item]});previous[mac]=item
   await ws.send_json({'sys':{'recordcount':len(previous),'currtime':int(time.time()),'channel':CHANNEL}})
   try:
    message=await asyncio.wait_for(ws.receive(),timeout=2)
    if message['type']=='websocket.disconnect':break
   except asyncio.TimeoutError:pass
 except WebSocketDisconnect:pass
