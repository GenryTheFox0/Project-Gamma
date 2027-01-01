"""Project GAMMA Beta 2. Package authored DDS and rebuild a local 360 ARC overlay."""
import argparse, hashlib, json, os, re, struct, sys, zipfile, zlib
from pathlib import Path
from contextlib import nullcontext
here = Path(__file__).resolve().parent
if not (here / 'gamma_mod.py').is_file():
    sys.path.insert(0,str(here.parent / 'modsdk'))
import gamma_mod as sdk
from gamma_mod import require, safe, new_path, mod_id, staging, publish

# Known local matching pairs only. Offsets are always read from the user's index.
BUILDS = {
 'b5c369847eefc7fa1d7b4080c4221a6854348b54d329cbc2e811883b8777c528':
 '5652803a6df91d5caed63af9ce1d15fed364ea15ad9825cab23c262bbb24e3f5',
 'ad22432b3484d079080047a5d6b8a0bffa54b7e8affba1d2273003d9b3c6090d':
 'fa6506b73759d2b359db70a11d25ebce7da3ee530c59aff43d4b260b2c040b8e',
}
BC = {18:b'DXT1',19:b'DXT3',20:b'DXT5'}
LIMIT = 64 << 20
def sha(data):
    return hashlib.sha256(data).hexdigest()

def index_bytes(root):
    path = safe(sdk.child(root,'index.ind'))
    require(path.stat().st_size <= 8 << 20,'Index too large')
    return path.read_bytes()

def index(root):
    b = index_bytes(root)
    expected = BUILDS.get(sha(b))
    require(expected, 'Unknown INDEX.IND. Select unmodified GAMMA RU or USA data/xenon.')
    offsets = struct.unpack_from('>%dI'%(1+struct.unpack_from('>I',b)[0]),b,4)
    for i in range(0,len(offsets)-1,2):
        a,p,e=offsets[i:i+3]
        if b[a:p].split(b'\0')[0] != b'Textures':
            continue
        n=struct.unpack_from('>I',b,p)[0]
        require(p+4+16*n == e,'Invalid Textures directory')
        keys=struct.unpack_from('>%dI'%n,b,p+4)
        return expected,dict(zip(keys,struct.iter_unpack('>III',b[p+4+4*n:e])))
    raise ValueError('Textures directory missing')

def dds(name, raw):
    require(re.fullmatch(r'[A-Za-z0-9_-]{1,128}',name), 'Use the exact internal texture name')
    require(128 <= len(raw) <= LIMIT and raw[:4]==b'DDS ',f'{name}: invalid DDS')
    header=struct.unpack_from('<31I',raw,4)
    h,w,n=header[2],header[3],header[6] or 1
    code=raw[84:88]
    require(header[0]==124 and header[18]==32 and header[19]&4 and code in BC.values()
            and header[27]==0 and header[5]<=1 and 0<max(w,h)<=8192 and min(w,h)>0
            and n<=max(w,h).bit_length(), f'{name}: expected flat BC1/2/3 (DXT1/3/5)')
    step=8 if code==b'DXT1' else 16
    sizes=[((max(1,w>>i)+3)//4)*((max(1,h>>i)+3)//4)*step for i in range(n)]
    require(128+sum(sizes)==len(raw),f'{name}: truncated or padded DDS')
    return w,h,n,step,code

def make(paths, mid, out):
    out=new_path(out)
    info={'schema':'gamma-dds-1','id':mod_id(mid),'sha256':{}}
    with staging(out.parent) as temp:
        packet=temp/'patch'
        total=0
        with zipfile.ZipFile(packet,'x',zipfile.ZIP_DEFLATED) as z:
            for src in paths:
                p=safe(src)
                total+=p.stat().st_size
                require(p.suffix.lower()=='.dds' and p.stat().st_size<=LIMIT and total<=4*LIMIT,'DDS limit')
                data=p.read_bytes()
                dds(p.stem,data)
                key=p.stem.lower()
                require(key not in info['sha256'] and len(info['sha256'])<256,'Duplicate or too many DDS')
                info['sha256'][key]=sha(data)
                z.writestr(key+'.dds',data)
            require(info['sha256'],'No DDS files')
            z.writestr('patch.json',json.dumps(info))
        publish(packet,out)
    print('DDS patch',out)

# Inverse Xenos addressing in 4x4 blocks. The packed mip tail shares a tile.
# See this project's Gamma/Source/unpack_mip.cpp and the EoR packed BC layout.
def address(x,y,pitch,step):
    v=(((y//32)*(pitch//32)+x//32)*64+((y>>1)&7)*8+(x&7))*step
    return ((y&1)<<4)|((((x>>3)&3)^((y>>3&1)<<1))<<6)|((y>>4&1)<<11)|(
            v&15)|((v&16)<<1)|((v&224)<<3)|((v>>8)<<12)

def layout(raw,name,data):
    w,h,n,step,code=dds(name,data)
    a=raw.find(b'\0',4,133)+1
    require(raw[:4]==b'LFXT' and a>5 and raw[4:a-1].lower()==name.lower().encode(),
            f'{name}: LFXT ID mismatch')
    d=struct.unpack('>13I',raw[-52:])
    mw,mh,metric,count=struct.unpack_from('>IIfI',raw,a+1)
    head=a+18+4*count
    require(1<=count<=14 and head+60<=len(raw) and raw[head-1]==0,
            f'{name}: streamed or unsupported texture')
    require((w,h)==(mw,mh) and BC.get(d[8])==code and d[9]==((h-1)<<13)|(w-1)
            and d[11]==((count-1)<<6) and d[7]>>31 and d[7]&3==2 and d[12]&4095==0xa00
            and struct.unpack_from('>II',raw,head)==(len(raw)-head-4,len(raw)-head-8),
            f'{name}: need {mw}x{mh} {BC.get(d[8])!r} in supported Xbox layout')
    if n < count:
        print(f'WARNING {name}: only {n}/{count} mip levels supplied. Distant levels keep original art.')
    if n > count:
        print(f'NOTE {name}: using first {count}/{n} mip levels.')
    return w,h,n,step,count,head

def replace(raw,name,data):
    w,h,n,step,count,head=layout(raw,name,data)
    lw,lh=(w-1).bit_length(),(h-1).bit_length()
    tail=max(0,min(lw,lh)-4) if count>1 else count
    output=bytearray(raw)
    src,cur=128,head+8
    used=set()
    for i in range(count):
        if i<=tail:
            pw,ph=(w,h) if not i else (max(1,(1<<lw)>>i),max(1,(1<<lh)>>i))
            pitch=((pw+127)//128)*32
            size=pitch*((ph+127)//128)*32*step
            start=cur
            cur+=size
        dx=dy=0
        if i>=tail:
            j=i-tail
            distance=(16>>j) if j<3 else (1<<(max(lw,lh)-tail))>>(j-2)
            if (lw>lh)==(j>=3): dx=distance//4
            else: dy=distance//4
        require(cur<=len(raw)-52,'Invalid mip extent')
        if i>=n: continue
        for y in range((max(1,h>>i)+3)//4):
            for x in range((max(1,w>>i)+3)//4):
                at=start+address(x+dx,y+dy,pitch,step)
                require(at+step<=cur and at not in used,'Invalid tile extent')
                if i>=tail: used.add(at)
                output[at:at+step]=data[src:src+step]
                src+=step
    require(cur==len(raw)-52 and len(output)==len(raw),'Unsupported packed tail')
    return output

def direct_info(raw,name,data):
    w,h,n,step,count,head=layout(raw,name,data)
    require(128<=min(w,h) and max(w,h)<=4096 and 1<=n<=14 and
            count<=max(w,h).bit_length(),f'{name}: unsupported direct dimensions/mips')
    # Match the two source pages in GammaSkins::replace, before any tiling change.
    mid=(w*h//(4 if step==8 else 2))&~4095
    pixels=memoryview(raw)[head+8:-52]
    require(mid+4096<=len(pixels),'Truncated source pages')
    tag=14695981039346656037
    for start in (0,mid):
        for byte in pixels[start:start+4096]:
            tag=((tag^byte)*1099511628211)&0xffffffffffffffff
    # D3D12 BC rows have 256-byte pitch and subresources start on 512-byte boundaries.
    footprint=0
    for level in range(min(n,count)):
        row=((max(1,w>>level)+3)//4)*step
        rows=(max(1,h>>level)+3)//4
        footprint=((footprint+511)&~511)+(rows-1)*((row+255)&~255)+row
    require(0<footprint<=32<<20,'Direct upload exceeds 32 MiB')
    return f'{tag:016x}.dds',footprint

def apply(patch,root,out,direct=False):
    expected,table=index(safe(root))
    arc=safe(sdk.child(root,'TEXTURES.ARC'))
    out=new_path(out)
    require(not out.is_relative_to(root.resolve()),'Output must be outside game data')
    require(safe(patch).stat().st_size<=5*LIMIT,'Patch too large')
    with zipfile.ZipFile(patch) as z, staging(out.parent) as temp:
        require(len(z.infolist())<=257 and z.getinfo('patch.json').file_size<=65536,'Manifest size')
        m=json.loads(z.read('patch.json'))
        require(isinstance(m,dict) and m.get('schema')=='gamma-dds-1','Wrong patch format')
        hashes=m.get('sha256')
        mid=mod_id(m.get('id'))
        require(isinstance(hashes,dict) and hashes and len(hashes)+1==len(z.infolist())
                and sum(p.file_size for p in z.infolist())<=4*LIMIT+65536,'Invalid entries')
        packet=temp/'mod'
        target=packet/'game/data/xenon/TEXTURES.ARC'
        dst=packet/'game/GammaDDS'
        (dst if direct else target.parent).mkdir(parents=True)
        digest=hashlib.sha256()
        used=0
        fingerprints=set()
        with arc.open('rb') as original,(nullcontext(original) if direct else target.open('xb+')) as f:
            while chunk:=original.read(1<<20):
                if not direct:f.write(chunk)
                digest.update(chunk)
            require(digest.hexdigest()==expected,'Wrong source TEXTURES.ARC')
            seen=set()
            for name,checksum in hashes.items():
                item=z.getinfo(name+'.dds')
                require(item.file_size<=(32<<20 if direct else LIMIT),'DDS size')
                data=z.read(item)
                require(sha(data)==checksum,'DDS hash mismatch')
                key=zlib.crc32(name.upper().encode())
                require(key in table and key not in seen,f'Unknown or repeated texture {name}')
                seen.add(key)
                off,size,_=table[key]
                require(100<=size<=LIMIT,'Unsupported resource size')
                f.seek(off)
                raw=f.read(size)
                require(len(raw)==size,'Incomplete texture record')
                if direct:
                    filename,footprint=direct_info(raw,name,data)
                    require(filename not in fingerprints,'Duplicate source fingerprint '+filename)
                    fingerprints.add(filename)
                    used+=footprint
                    require(used<=192<<20,'Direct uploads exceed 192 MiB')
                    with (dst/filename).open('xb') as output:
                        output.write(data)
                    require(sha((dst/filename).read_bytes())==checksum,'Direct DDS verification failed')
                    print(name,filename,footprint,'upload bytes')
                    continue
                updated=replace(raw,name,data)
                f.seek(off)
                f.write(updated)
                f.seek(off)
                require(f.read(size)==updated,'Verification failed')
        (packet/'mod.json').write_text(json.dumps({'schema':1,'id':mid,'name':mid,'version':'1.0.0'}),encoding='utf-8')
        sdk.check(packet)
        publish(packet,out)
    print('Local GAMMA mod',out)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='action',required=True)
    pack=sub.add_parser('make')
    pack.add_argument('--id',required=True)
    pack.add_argument('dds',type=Path,nargs='+')
    pack.add_argument('--out',required=True,type=Path)
    for action in ('direct','apply'):
        use=sub.add_parser(action)
        use.add_argument('patch',type=Path)
        use.add_argument('--xenon',type=Path,required=True)
        use.add_argument('--out',required=True,type=Path)
    args=parser.parse_args()
    if args.action=='make': make(args.dds,args.id,args.out)
    else: apply(args.patch,args.xenon,args.out,direct=args.action=='direct')

if __name__=='__main__':
    try: main()
    except (ValueError, KeyError, OSError, zipfile.BadZipFile, struct.error) as error:
        sys.exit(f'GAMMA DDS: {error}')
