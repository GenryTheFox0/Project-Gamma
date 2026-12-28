"""Verify the retail street visuals and their breakable stages in RU and USA data.

Reads the original files. The generated list contains only stage-zero model keys.
Usage: python -B next/street_props_catalog.py --work <private QA directory>
"""
from pathlib import Path
import argparse, csv, hashlib, json, re, struct, sys, zlib
from collections import defaultdict

root=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(root/'source/pc2008_mod/tools'),str(root/'source/ci')]
from audit_hulk_pc_x360_ui_assets import parse_index
from breakable_codec import envelope, schema

DATA_PATHS=(root/'Beta4/Play/RU_Game/data/xenon',
            root/'Beta4/Play/TRG/Base/IncredibleHulk/games/incredible_hulk/game/data/xenon')
STREET=re.compile(
    r'(?:cp_(?:bench(?:_cluster[abc])?|cement_bench|trashcan_0[01])|'
    r'p_(?:city_)?(?:busstopa|cafechaira|constructionsigna|firehydrant[ab]|gassigna|'
    r'groundflagpolea|lamppost_centralparka|mailbox[ab]|midtown_lampposta|'
    r'newsbox(?:[a-g](?:_red)?)?|news?stand[ab]|park_chesstable|parkingmeterb|'
    r'phoneboxb?|picnictable[ab]|streetbencha|streetlight[ab]|'
    r'trafficlight(?:[abde]|_centralparka)|trafficsign[ab]|trashcana|'
    r'trashcan_(?:centralpark|lowerclass|middleclass|time_square|universal)a|'
    r'wallhydrant[abc]|dumpstera|storefrontsign_(?:128x64|32x32|32x64_[ab]|64x32))'
    r'(?:_cluster[a-e])?(?:_unbroken)?|tree_[a-f]_x?small(?:_noleaves|_full_leaves)?)')

def u32(b,p): return struct.unpack_from('>I',b,p)[0]
def key(name):return zlib.crc32(name.upper().encode('ascii'))
def cstr(buf,at=0):return buf[at:buf.index(0,at)].decode('ascii')

def city_tail(folder,index):
    # Skip texture and model members. Read only the metadata and objects at
    # the end of the packed city slot, independently of the standalone files.
    i,n,res=index['datasets'][0x3e7248ba]
    assert not res
    with (folder/'DATASETS.ARC').open('rb') as f:
        f.seek(i)
        prefix=f.read(40)
        assert cstr(prefix,13)=='levels_city_0x33da9c9f'
        pos=i+u32(prefix,0)
        pieces=[]
        for member in range(2425):
            f.seek(pos)
            length=u32(f.read(4),0)
            assert length>=30 and pos+4+length<=i+n
            if member>=2400:
                header=f.read(30)
                assert header[:4]==b'PK\x03\x04'
                data=zlib.decompress(f.read(length-30),-15)
                assert len(data)==struct.unpack_from('<I',header,22)[0]
                pieces.append(data)
            pos+=4+length
        assert pos==i+n
    tail=b''.join(pieces)
    def group(group_name):
        tag=group_name.encode()+b'\0'
        assert tail.count(tag)==1
        at=tail.index(tag)+len(tag)
        count=u32(tail,at); at+=4
        records={}
        for _ in range(count):
            k,size,res=struct.unpack_from('>III',tail,at);at+=12
            assert k in index[group_name.lower()] and not res and size and at+size<=len(tail)
            records[k]=tail[at:at+size];at+=size
        assert len(records)==count
        return records
    return group('QuickDatas'),group('Objects')

def collect(folder):
    p=parse_index((folder/'index.ind').read_bytes())
    assert p['endianness']=='big'
    index={g.lower():{int(rec['hash'],16):(rec['offset'],rec['size'],rec['reserved'])
                      for rec in lst} for g,lst in p['groups'].items()}
    blobs={g:(folder/(g[:8].upper()+'.ARC')).read_bytes()
           for g in ('objects','qdmetadatas','quickdatas')}
    def record(group,k):
        off,n,res=index[group][k]; data=blobs[group][off:off+n]
        assert not res and len(data)==n
        return data
    data_schema=schema(record('qdmetadatas',0x9e3a10af),'>','Data')
    stage_schema=schema(record('qdmetadatas',0x6bf3f4d9),'>','Stage')
    assert (20,b'LODDistSq',b'&float',False) in data_schema
    assert (56,b'stages',b'&bruceclasslib_BruceBreakableStage',True) in data_schema
    assert (44,b'model',b'&u32',False) in stage_schema
    assert (60,b'disabledSubmodel',b'&u32',False) in stage_schema
    city_qd,city_obj=city_tail(folder,index)
    records={}; by_model=defaultdict(set)
    needle=struct.pack('>IIB',key('BreakableData'),0,ord('d'))
    for k in index['objects']:
        b=record('objects',k)
        at=b.find(needle)
        if at<0:continue
        name=cstr(b)
        if cstr(b,len(name)+5)!='EIBruceBreakable':continue
        q=u32(b,at+len(needle))
        if q not in index['quickdatas']:continue
        raw=record('quickdatas',q)
        if b'&bruceclasslib_BruceBreakableData\0' not in raw:continue
        h,d,fix,string=envelope(raw,'>')
        assert string(fix[0])==b'&bruceclasslib_BruceBreakableData'
        start=u32(d,56)
        if not start:continue
        assert string(fix[start])==b'&bruceclasslib_BruceBreakableStage'
        m=u32(d,start+44)
        by_model[m].add(name)
        if not STREET.fullmatch(name) or not m:continue
        path=cstr(b,at+len(needle)+4)
        label=path.rsplit('\\',1)[-1].rsplit('.',1)[0].lower()
        assert key(name)==k and key(label)==q and cstr(raw,40).lower()==label[:31]
        assert struct.unpack_from('>f',d,20)[0]==90000.0
        # The normal, non-skeletal, intact path goes to the 64-byte visual,
        # not to animated, alternate submodel or broken display components.
        assert not u32(d,44) and not u32(d,start+60) and u32(d,start-4)==2
        if q in city_qd:assert raw==city_qd[q]
        if k in city_obj:assert b==city_obj[k]
        records[k]=(name,q,m,label,k in city_obj,q in city_qd)
    models={}; rows=[]; excluded=[]
    with (folder/'MODELS.ARC').open('rb') as f:
        for k,(name,q,m,label,packed_object,packed_qd) in sorted(records.items()):
            off,n,res=index['models'][m]
            assert not res
            f.seek(off); model=f.read(n)
            model_name=cstr(model,6).lower()
            assert key(model_name)==m
            if not STREET.fullmatch(model_name) or any(not STREET.fullmatch(s) for s in by_model[m]):
                excluded.append([name,model_name,sorted(by_model[m])])
                continue
            fingerprint=hashlib.sha256(model).hexdigest()
            pair=(model_name,q,n,fingerprint)
            assert m not in models or models[m]==pair
            models[m]=pair
            rows.append((name,f'{k:08x}',label,f'{q:08x}',model_name,f'{m:08x}',n,packed_object,packed_qd,fingerprint))
    return models,rows,excluded

def render(models):
    lines=['// Verified stage-zero model keys. Rebuild with street_props_catalog.py.']
    for k,(name,_,_,_) in sorted(models.items()):
        lines.append(f'    0x{k:08x}u, // {name}')
    return '\n'.join(lines)+'\n'

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--work',type=Path,required=True)
    d=parser.parse_args().work.resolve()
    if d==root or root in d.parents:raise ValueError('Specify a private QA folder outside the game')
    d.mkdir(exist_ok=True,parents=True)
    a=collect(DATA_PATHS[0])
    assert a==collect(DATA_PATHS[1])
    models,rows,excluded=a
    import camera_hook_inspect as c
    assert c.string(0x820037d8)==b'EIBruceBreakable'
    assert c.dest(c.word(0x820035a8+124))==0x821f2370
    assert c.dest(c.word(0x820740d8+44))==0x826fcd38
    assert [c.number(0x82e318a0+4*i) for i in range(6)]==[100,300,1000,1000,3000,4500]
    assert [c.number(addr) for addr in [0x82001228,0x82002ac4,0x82002b40,0x820139c8,0x82017898,0x82002a9c]]==[2,50,100,200,400,500]
    # The game's loop at 826FC984 already selects a 500-unit extent for
    # these models, so the 4500 far tier is left intact even in our list.
    long_models={c.word(0x82073df8+4*i) for i in range(33)}
    long_names=sorted(models[m][0] for m in long_models if m in models)
    assert len(long_names)==17 and all(n.startswith('tree_') for n in long_names)
    models={m:v for m,v in models.items() if m not in long_models}
    rows=[row for row in rows if int(row[5],16) in models]
    assert len(models)==71 and len(rows)==83
    text=render(models)
    (d/'street_props_models.inc').write_text(text,encoding='utf-8')
    source=Path(__file__).with_name('street_props_models.inc')
    if source.is_file():assert source.read_text(encoding='utf-8-sig')==text
    with (d/'street_props.csv').open('w',newline='',encoding='utf-8') as f:
        w=csv.writer(f)
        w.writerow(('object','object_key','quickdata','quickdata_key','intact_model','model_key','model_bytes','in_city_objects','in_city_qd','model_sha256'))
        w.writerows(rows)
    report={'versions':['RU','USA'],'models':len(models),'owners':len(rows),
            'shared_model_qd_matches':len({r[5] for r in rows if r[8]}),
            'shared_object_matches':sum(r[7] for r in rows),
            'already_long_range':long_names,'excluded_ambiguous_routes':excluded}
    (d/'street_props_catalog.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(report)
if __name__=='__main__':main()


