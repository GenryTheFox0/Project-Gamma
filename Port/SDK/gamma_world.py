"""Synchronize Gamma World coordinate changes with the original EoR datasets.
Always create a new mod directory. No in-place editing or external tools."""
import argparse, hashlib, json, math, struct, sys, zlib
from collections import Counter
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
if not (here/'gamma_dds.py').is_file():
    sys.path.insert(0,str(here.parent/'dds'))
    sys.path.insert(0,str(here.parent/'modsdk'))
import gamma_dds as g
from gamma_dds import sdk,require,safe

OBJECT_SHA='35c9a1d502f62a0fd4e3ef73da204195ead4598f132f21763f66d168d7801815'
DATA_SHA={
 '5652803a6df91d5caed63af9ce1d15fed364ea15ad9825cab23c262bbb24e3f5':
 '8cffa152284c2d01278248e4f3a39243e02c302e63a50f45844862f4a0173975',
 'fa6506b73759d2b359db70a11d25ebce7da3ee530c59aff43d4b260b2c040b8e':
 '4ee64338b1623a5011791573ebab119238517f117c5be86136369a7257dfcede'}
SUB=Path('game/data/xenon')
def u(data,p=0): return struct.unpack_from('>I',data,p)[0]

def read_index(root):
    path=safe(sdk.child(root,'index.ind'))
    require(path.stat().st_size<=8<<20,'Index too large')
    data=path.read_bytes()
    require(g.sha(data) in g.BUILDS,'Unknown index')
    offsets=struct.unpack_from('>%dI'%(1+u(data)),data,4)
    groups={}
    for i in range(0,len(offsets)-1,2):
        a,b,c=offsets[i:i+3]
        name=data[a:b].split(b'\0')[0].lower()
        n=u(data,b)
        keys=struct.unpack_from('>%dI'%n,data,b+4)
        groups[name]=dict(zip(keys,struct.iter_unpack('>III',data[b+4+4*n:c])))
    return groups,DATA_SHA[g.BUILDS[g.sha(data)]]

def coordinates(record):
    # Same supported Orient vector / transform layouts as Gamma World Project.cs.
    pos=0
    while True:
        where=record.find(b'\x9f\xae\x2a\x4b\0\0\0\0m',pos)
        if where<0:break
        pos=where+1
        i=where+11
        length=int.from_bytes(record[i-2:i],'big')
        if (length not in (16,64) or i<25 or i+length>=len(record) or
            record[i+length]!=187 or record[i-21]!=187 or record[i-16]!=187 or
            record[i-25:i-21].lower()!=b'.ma\0'): continue
        a=i-26
        while a>=0 and a>i-256 and record[a] not in (47,92):a-=1
        if a<0 or a<=i-256 or a>=i-26:continue
        yield i+length-16,record[a+1:i-25].decode('ascii','replace')

def changes(source,edited,index):
    require(len(source)==len(edited)==21646272 and g.sha(source)==OBJECT_SHA,
            'Expected the original USA OBJECTS.ARC and an equally sized editor export')
    verified=bytearray(source)
    result={}
    nodes=0
    for rid,(off,size,_) in index.items():
        old=source[off:off+size]
        new=edited[off:off+size]
        if old==new:continue
        positions=[]
        for at,name in coordinates(old):
            if old[at:at+12]==new[at:at+12]: continue
            xyz=struct.unpack_from('>fff',new,at)
            require(all(math.isfinite(v) and abs(v)<=1000000 for v in xyz),'Invalid XYZ')
            verified[off+at:off+at+12]=new[at:at+12]
            positions.append((at,name))
            nodes+=1
        result[rid]=old,new,positions
    require(result and verified==edited,'No changes or bytes outside verified XYZ changed')
    print(f'Validated {nodes} XYZ edits in {len(result)} Objects records')
    return result

def inflate(payload,size):
    d=zlib.decompressobj(-15)
    result=d.decompress(payload,65537)
    require(len(result)==size and d.eof and not d.unused_data and not d.unconsumed_tail,'DEFLATE extent')
    return result

def empty(length):
    # Byte-aligned empty DEFLATE blocks after SYNC_FLUSH, with a final BFINAL.
    tails=(b'\x01\0\0\xff\xff',b'\x02\x04\0\0\xff\xff',b'\x03\0',
           b'\x02\x0c\0',b'\x02\x08\x30\0')
    tail=tails[length%5]
    require(length>=len(tail),'Insufficient DEFLATE space')
    return b'\0\0\0\xff\xff'*((length-len(tail))//5)+tail

def expand(raw):
    pos=u(raw)
    require(13<=pos<=len(raw) and raw[4:9]==b'\x01\0\x01\0\0','Platform header')
    data=bytearray(raw[:pos])
    blocks=[]
    while pos<len(raw):
        if len(raw)-pos<4 or not u(raw,pos):
            require(not any(raw[pos:]),'Unexpected data outside block')
            break
        end=pos+4+u(raw,pos)
        require(pos+34<=end<=len(raw),'Compressed block outside original slot')
        h=struct.unpack_from('<I5H3I2H',raw,pos+4)
        require(h[:7]==(0x04034b50,0,0,8,0,0,0) and h[7]==end-pos-34
                and 0<h[8]<=65536 and h[9:]==(0,0),'Invalid compression header')
        blocks.append((pos+34,end,len(data),h[8]))
        data.extend(inflate(raw[pos+34:end],h[8]))
        pos=end
    return data,blocks

def records(data,key,groups):
    at=13
    def text():
        nonlocal at
        end=data.index(0,at,at+512)
        val=bytes(data[at:end]);at=end+1
        return val
    require(zlib.crc32(text().upper())==key and u(data,9)<=26,'Dataset identity')
    for _ in range(u(data,9)):
        group=text().lower()
        n=u(data,at);at+=4
        require(group in groups and n<=len(groups[group]),'Dataset group bounds')
        for _ in range(n):
            rid,size,flags=struct.unpack_from('>III',data,at)
            at+=12
            require(rid in groups[group] and not flags and size and at+size<=len(data),'Record extent')
            if group==b'objects':
                require(groups[group][rid][1]==size,'Object size mismatch')
                yield rid,at,size
            at+=size
    require(at==len(data),'Unexpected bytes after dataset')

def pack(data,blocks,raw,dirty):
    # Keep decoded block boundaries and slot size. If a changed block grows,
    # reclaim space from another block in the same slot, never the next slot.
    if not blocks:return bytes(data)
    compressed=[raw[s:e] for s,e,_,_ in blocks]
    goal=sum(map(len,compressed))
    def encode(i,mem=8,flush=zlib.Z_FINISH):
        _,_,p,n=blocks[i]
        engine=zlib.compressobj(9,zlib.DEFLATED,-15,mem)
        return engine.compress(data[p:p+n])+engine.flush(flush)
    for i in dirty:compressed[i]=encode(i)
    delta=goal-sum(map(len,compressed))
    if delta:
        donors=sorted(range(len(blocks)),key=lambda i:min(abs(i-j) for j in dirty))
        for i in donors:
            for mem in (8,7,6,9,5,4):
                candidate=encode(i,mem)
                room=delta+len(compressed[i])-len(candidate)
                if room==0:
                    compressed[i]=candidate
                    delta=0
                    break
                if room>=2:
                    flushed=encode(i,mem,zlib.Z_SYNC_FLUSH)
                    extra=delta+len(compressed[i])-len(flushed)
                    if extra>=2:
                        compressed[i]=flushed+empty(extra)
                        delta=0
                        break
                if len(candidate)<len(compressed[i]):
                    delta=room
                    compressed[i]=candidate
            if not delta:break
    require(not delta,'Cannot keep original dataset size. No output published.')
    rebuilt=bytearray(data[:u(raw)])
    for (s,e,_,_),payload in zip(blocks,compressed):
        header=bytearray(raw[s-34:s])
        struct.pack_into('>I',header,0,len(payload)+30)
        struct.pack_into('<I',header,22,len(payload))
        rebuilt.extend(header);rebuilt.extend(payload)
    rebuilt.extend(raw[blocks[-1][1]:])
    require(len(rebuilt)==len(raw),'Changed slot extent')
    return rebuilt

def sync(raw,key,groups,edits,counts):
    data,blocks=expand(raw)
    hits=[]
    for rid,at,size in records(data,key,groups):
        if rid not in edits:continue
        old,new,positions=edits[rid]
        require(data[at:at+size]==old,f'Embedded object {rid:08X} differs from source')
        data[at:at+size]=new
        hits.append((rid,at,size))
    if not hits:return None
    dirty=[i for i,(s,e,p,n) in enumerate(blocks)
           if any(a<p+n and a+size>p for _,a,size in hits)
           and data[p:p+n]!=inflate(raw[s:e],n)]
    output=pack(data,blocks,raw,dirty)
    decoded,after=expand(output)
    require(decoded==data and [b[2:] for b in after]==[b[2:] for b in blocks],
            'Dataset round-trip mismatch')
    found=[(r,p,n) for r,p,n in records(decoded,key,groups) if r in edits]
    require(found==hits and all(decoded[p:p+n]==edits[r][1] for r,p,n in found),
            'Missing edited object after decompression')
    counts.update(r for r,_,_ in found)
    print(f'Dataset {key:08X}: {len(hits)} matched, edited blocks {dirty}, {len(output)} bytes')
    return output

def execute(root,source,out):
    root,source,out=safe(root),safe(source),sdk.new_path(out)
    require(not out.resolve().is_relative_to(root.resolve()) and
            not out.resolve().is_relative_to(source.resolve()),'Choose a new independent output')
    groups,digest=read_index(root)
    sdk.check(source)
    manifest=json.loads(safe(source/'mod.json').read_text(encoding='utf-8-sig'))
    mid=sdk.mod_id(out.name)
    manifest['id']=mid
    src=safe(sdk.child(root,'OBJECTS.ARC'))
    mod=safe(source/SUB/'OBJECTS.ARC')
    require(src.stat().st_size==mod.stat().st_size==21646272,'Object archive size')
    edited=mod.read_bytes()
    edits=changes(src.read_bytes(),edited,groups[b'objects'])
    archive=safe(sdk.child(root,'DATASETS.ARC'))
    slots=sorted((p,n,k) for k,(p,n,_) in groups[b'datasets'].items())
    counts=Counter()
    with sdk.staging(out.parent) as tmp:
        packet=tmp/'rebuilt'
        (packet/SUB).mkdir(parents=True)
        (packet/SUB/'OBJECTS.ARC').write_bytes(edited)
        (packet/'mod.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
        dest=packet/SUB/'DATASETS.ARC'
        with archive.open('rb') as f,dest.open('xb+') as target:
            h=hashlib.sha256()
            while chunk:=f.read(1<<20):
                target.write(chunk);h.update(chunk)
            require(h.hexdigest()==digest,'Unexpected DATASETS.ARC')
            for i,(off,length,key) in enumerate(slots):
                boundary=slots[i+1][0] if i+1<len(slots) else f.tell()
                require(off+length<=boundary,'Overlapping datasets')
                target.seek(off)
                raw=target.read(length)
                pos=u(raw)
                while pos+4<=length and u(raw,pos):pos+=4+u(raw,pos)
                if pos>length:
                    require(pos-length<=4095 and off+pos<=boundary,'Unsafe slot extent')
                    raw+=target.read(pos-length)
                updated=sync(raw,key,groups,edits,counts)
                if updated is None:continue
                require(updated[length:]==raw[length:],'Would modify bytes outside the index')
                target.seek(off);target.write(updated[:length]);target.seek(off)
                require(target.read(length)==updated[:length],'Readback mismatch')
        for rid,(old,new,positions) in edits.items():
            label=old.split(b'\0',1)[0].decode('ascii','replace')
            print(f'Objects {rid:08X} {label}: {counts[rid]} embedded copies' if counts[rid] else
                  f'WARNING {rid:08X} {label}: no embedded Objects record; OBJECTS.ARC only.')
        if not counts:dest.unlink()  # temporary verified file in this staging folder only
        sdk.check(packet)
        sdk.publish(packet,out)
    print(f'PASS {len(slots)} datasets, {sum(counts.values())} embedded copies. Output {out}')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('xenon','mod','out'):p.add_argument('--'+name,required=True,type=Path)
    args=p.parse_args()
    try: execute(args.xenon,args.mod,args.out)
    except (ValueError,OSError,struct.error,zlib.error) as error:
        sys.exit(f'GAMMA World: {error}')
