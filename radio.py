import struct,time,serial
from serial.tools import list_ports

def crc(data):
 c=65535
 for b in data:
  c^=b
  for _ in range(8): c=(c>>1)^(0x8408 if c&1 else 0)
 return c

def pack(n):
 out=bytearray()
 while n>=128: out.append((n&127)|128); n>>=7
 return bytes(out)+bytes([n])

def unpack(b,i=0):
 n=0
 for s in range(0,35,7):
  x=b[i];i+=1;n|=(x&127)<<s
  if x<128:return n,i
 raise ValueError('invalid integer')

def hdlc(b):
 b+=struct.pack('<H',crc(b)^65535);out=bytearray([126])
 for x in b:out.extend([125,x^32] if x in (126,125,17,19,248) else [x])
 return bytes(out)+b'\x7e'

class Radio:
 def __init__(self,port):
  if not port:
   port=next((p.device for p in list_ports.comports() if (p.vid,p.pid)==(0x1cf1,0x0030)),None)
  if not port:raise RuntimeError('Specify OEPL_PORT')
  self.s=serial.Serial(port,115200,timeout=.002);self.tid=0;self.buf=bytearray();self.esc=False;self.frames=[];self.s.reset_input_buffer();self.s.write(b'\x7e')
 def send(self,cmd,payload=b''):
  self.tid=self.tid%15+1;self.s.write(hdlc(bytes([128|self.tid])+pack(cmd)+payload));return self.tid
 def receive(self):
  if not self.frames:
   for x in self.s.read(self.s.in_waiting or 1):
    if x==126:
     if len(self.buf)>=3 and crc(self.buf)==0xf0b8:self.frames.append(bytes(self.buf[:-2]))
     self.buf.clear();self.esc=False
    elif self.esc:self.buf.append(x^32);self.esc=False
    elif x==125:self.esc=True
    else:self.buf.append(x)
    if len(self.buf)>1024:self.buf.clear()
  while self.frames:
   b=self.frames.pop(0)
   try:
    cmd,i=unpack(b,1);p,i=unpack(b,i)
    if cmd==6:return b[0]&15,p,b[i:]
   except (ValueError,IndexError):pass
 def request(self,cmd,p,v=b''):
  tid=self.send(cmd,pack(p)+v);end=time.monotonic()+3
  while time.monotonic()<end:
   r=self.receive()
   if r and r[0]==tid:
    if r[1]==p:return r[2]
    if r[1]==0:raise RuntimeError(f'Property {p:#x}: status {unpack(r[2])[0]}')
  raise TimeoutError(f'Property {p:#x}')
 def start(self,ch):
  version=self.request(2,2).rstrip(b'\0').decode();self.send(1,b'\x02');end=time.monotonic()+3
  while time.monotonic()<end:
   r=self.receive()
   if r and r[:2]==(0,0) and unpack(r[2])[0]==114:break
  else:raise TimeoutError('Reset')
  for p,v in [(0x20,1),(0x21,ch),(0x38,2),(0x3b,1),(0x37,1)]:self.request(3,p,bytes([v]))
  return version
 def transmit(self,frame,ch):
  frame+=b'\0\0';return self.send(3,pack(0x71)+struct.pack('<H',len(frame))+frame+bytes([ch,0,0,1]))
 def close(self):self.s.close()
