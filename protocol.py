import struct,hashlib
from PIL import Image,ImageOps
PAN=0x4447
PROFILES={3:dict(name='ST-GR22080',width=212,height=104,rotation=270),4:dict(name='ST-GR26080',width=296,height=152,rotation=270)}
def checksum(b):return bytes([sum(b)&255])+b

def parse(value):
 if len(value)<2:return
 n=struct.unpack_from('<H',value)[0]
 if not 5<=n<=127 or len(value)<n+28:return
 f=value[2:2+n-2];m=value[n+2:]
 if struct.unpack_from('<H',m,2)[0]&5 or m[18]:return
 if len(f)<5:return
 fc=struct.unpack_from('<H',f)[0];dm=(fc>>10)&3
 if fc&7!=1 or fc&8 or (fc>>12)&3>1 or dm not in (2,3) or fc>>14!=3:return
 dp=struct.unpack_from('<H',f,3)[0];i=5+(2 if dm==2 else 8)
 if len(f)<i+9:return
 sp=dp
 if not fc&64:sp=struct.unpack_from('<H',f,i)[0];i+=2
 if PAN not in (dp,sp) or len(f)<i+9:return
 return f[i:i+8][::-1].hex().upper(),f[i+8],f[i+9:],struct.unpack_from('<b',m)[0],m[7]

def frame(mac,ap,seq,kind,payload):return struct.pack('<HBH',0xcc41,seq,PAN)+bytes.fromhex(mac)[::-1]+bytes.fromhex(ap)[::-1]+bytes([kind])+payload

def encode(image,profile,color=False):
 w,h=profile['width'],profile['height'];im=ImageOps.contain(image.convert('RGB'),(w,h));canvas=Image.new('RGB',(w,h),'white');canvas.paste(im,((w-im.width)//2,(h-im.height)//2));canvas=canvas.rotate(profile['rotation'],expand=True)
 if not color:return ImageOps.invert(canvas.convert('L')).convert('1').tobytes(),0x20
 black=Image.new('1',canvas.size);red=Image.new('1',canvas.size)
 for i,(r,g,b) in enumerate(canvas.getdata()):
  isred=r>100 and r>g*1.5 and r>b*1.5;xy=(i%canvas.width,i//canvas.width)
  if isred:red.putpixel(xy,1)
  elif .299*r+.587*g+.114*b<128:black.putpixel(xy,1)
 return black.tobytes()+red.tobytes(),0x21

def version(data):return hashlib.md5(data).digest()[:8]
def availability(data=b'',kind=0,interval=1):return checksum(struct.pack('<8sIBBH',version(data) if data else b'\0'*8,len(data),kind,0,interval))
def parts(data,block,mask):
 chunk=data[block*4096:(block+1)*4096]
 if not chunk:return
 b=(struct.pack('<HH',len(chunk),sum(chunk)&65535)+chunk).ljust(4158,b'\0')
 for i in range(42):
  if mask[i//8]&(1<<(i%8)):yield checksum(bytes([block,i])+b[i*99:(i+1)*99])

def decode_preview(data,profile,color):
 import io
 w,h=profile['width'],profile['height'];rot=profile['rotation'];size=(h,w) if rot in (90,270) else (w,h)
 n=size[0]*size[1]//8
 black=Image.frombytes('1',size,data[:n]);out=Image.new('RGB',size,'white');out.paste('black',mask=black)
 if color:out.paste('red',mask=Image.frombytes('1',size,data[n:]))
 buf=io.BytesIO();out.rotate(-rot,expand=True).save(buf,format='PNG');return buf.getvalue()
