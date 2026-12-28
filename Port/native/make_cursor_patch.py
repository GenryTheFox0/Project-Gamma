from pathlib import Path
import zlib,struct,hashlib,subprocess as sp,os,numpy as np
here=Path(__file__).parent.resolve()
b=here.parent
old=b/'native-light/out/GammaBeta3.exe'
new=here/'out/GammaBeta3.exe'
delta=here/'out/cursor.delta'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(old)=='ac2c72436c38686f54533560707d8a208684eceed107b0d35c4ac2600bc1a663'
a=old.read_bytes();c=new.read_bytes()
diff=bytearray(struct.pack('<I',len(c)))
for i in range(0,len(c),4096):
 chunk=c[i:i+4096]
 lo=max(0,i-16384)
 hi=min(len(a),i+20480)
 at=min(i,len(a)-len(chunk))
 if a[at:at+len(chunk)]!=chunk:
  best=0
  for off in (0,255,536,1213,2059,3495):
   if off+24>len(chunk):continue
   probe=chunk[off:off+24]
   n=a.find(probe,lo,hi)-off
   if n<0 or n+len(chunk)>len(a):continue
   score=sum(a[n+k:n+k+16]==chunk[k:k+16] for k in range(0,len(chunk),128))
   if score>best:at,best=n,score
   if score>=30:break
 diff+=struct.pack('<I',at)
 diff+=(np.frombuffer(chunk,'u1')-np.frombuffer(a,'u1',len(chunk),at)).tobytes()
d=zlib.compressobj(6,zlib.DEFLATED,-15)
delta.write_bytes(d.compress(diff)+d.flush())
print(sha(new),delta.stat().st_size)
