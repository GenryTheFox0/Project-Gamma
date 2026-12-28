"""Verify the in-memory city overlay against original Xbox data and QA logs.

python -B next/city_fix_test.py --baseline <compiled overlays> --work <private folder> --datasets --syntax
python -B next/distance_test.py --log <run.err> [--stock] [--captures] [--buildings]
The log check is for the default PC preset or its original-values comparison.
"""
import argparse
import json
from pathlib import Path
import re
import struct
import sys
import zlib

root=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(root/'source/pc2008_mod/tools'),str(root/'source/ci')]
from xbox_dataset_slots import decode_slot
from audit_hulk_pc_x360_ui_assets import parse_index

LEVEL=0x6fd2a39f
BLOCK=0x79b2c4be
ROOF1=0x7046b6ed
ROOF2=0x7d58c6aa
SKY=0xff0a24d7
# Property position within the *record*, based on the original class
# metadata. No hardcoded member offsets or member hashes from the C++.
FIELDS={
    LEVEL: [(436,(2000,3000,6000)),(360,(50,100,300))],
    BLOCK: [(602,(200,300,500))],
    ROOF1: [(136,(300,450,750))],
    ROOF2: [(136,(500,750,1250))],
    SKY: [(3508,(2000,)*3),(4667,(2000,)*3)]
}


def fixtures(folder):
    p=parse_index((folder/'index.ind').read_bytes())
    assert p['endianness']=='big'
    index={g.lower():{int(rec['hash'],16):(rec['offset'],rec['size'],rec['reserved'])
                      for rec in lst} for g,lst in p['groups'].items()}
    output=bytearray()
    with (folder/'DATASETS.ARC').open('rb') as stream:
        for key,group,records,file in [
                (0x18fd4c05,'quickdatas',[LEVEL],'QUICKDAT.ARC'),
                (0x721aafde,'quickdatas',[LEVEL],'QUICKDAT.ARC'),
                (0x3e7248ba,'objects',[ROOF1,BLOCK,ROOF2,SKY],'OBJECTS.ARC')]:
            offset,size,reserved=index['datasets'][key]
            assert not reserved
            stream.seek(offset)
            raw=stream.read(size)
            name,groups,issues=decode_slot(raw,b'',index,key)
            assert not issues['extended_bytes'] and not issues['padding_bytes']
            pending={}
            with (folder/file).open('rb') as disk:
                for rid in records:
                    payload=groups[group][rid]
                    pos,extent,_=index[group][rid]
                    disk.seek(pos)
                    assert disk.read(extent)==payload
                    pending[rid]=struct.pack('>III',rid,len(payload),0)+payload
            at=struct.unpack_from('>I',raw)[0]
            if key==0x3e7248ba:
                # First decoded member marks the start of this city's model
                # generation. The game recognizes models by owner, key and size.
                length=struct.unpack_from('>I',raw,at)[0]
                member=zlib.decompress(raw[at+34:at+4+length],-15)
                assert member.startswith(b'ToneMapCurves\0')
                output+=struct.pack('<III',length,len(member),len(groups['models']))+member
                for rid,payload in groups['models'].items():
                    output+=struct.pack('<II',rid,len(payload))
            found=[]
            while at<len(raw):
                length=struct.unpack_from('>I',raw,at)[0]
                member=zlib.decompress(raw[at+34:at+4+length],-15)
                at+=length+4
                expected=[bytearray(member) for _ in range(3)]
                matched=False
                for rid,value in pending.items():
                    i=member.find(value[:24])
                    if i<0:continue
                    assert rid not in found
                    found.append(rid)
                    n=min(len(value),len(member)-i)
                    assert member[i:i+n]==value[:n]
                    if n!=len(value):
                        # The second copy of Levels spans two members.
                        assert rid==LEVEL and key==0x721aafde
                        n2=struct.unpack_from('>I',raw,at)[0]
                        tail=zlib.decompress(raw[at+34:at+4+n2],-15)
                        assert tail.startswith(value[n:])
                    for field,values in FIELDS[rid]:
                        start=i+12+field
                        assert struct.unpack_from('>f',member,start)[0]==values[0]
                        for target,v in zip(expected,values):
                            struct.pack_into('>f',target,start,v)
                    matched=True
                if matched:
                    output+=struct.pack('<II',length,len(member))+member+b''.join(expected)
            assert set(pending)==set(found)
            print('PASS',name.decode(),'embedded identities and standalone bytes:',len(found),flush=True)
    return bytes(output)


def check_log(path,stock):
    log=path.read_text(encoding='utf-8',errors='replace')
    expected={'city/2415':1,'city/2416':2,'city/2424':0}
    for level in ['_app_/304','global/530']:
        if f'DATASETS {level} verified' in log:expected[level]=2
    if len(expected)==3:raise ValueError('No decoded Levels member in run')
    if stock and re.search(r'DATASETS \S+ field=|upgraded building #',log):
        raise ValueError('The baseline unexpectedly contains a city edit')
    for name,count in expected.items():
        if f'DATASETS {name} verified, edits={0 if stock else count}' not in log:
            raise ValueError(f'No verified {name} overlay')
    if not stock:
        for i,v in enumerate((3000,100,300,450,750)):
            if not re.search(fr'DATASETS \S+ field={i} value={v}\.00\b',log):
                raise ValueError(f'Missing value for field {i}')
    distance=2000 if stock else 2400
    pattern=(r'atmosphere site=(\d) near=0\.000 far=2000\.000 render=(\d+\.\d+) '
             r'reciprocal=(\d+\.\d+) setting=(\d+)% applied=(\d)')
    for site,render,inverse,percent,changed in re.findall(pattern,log):
        if (float(render)==distance and abs(float(inverse)-1/distance)<1e-9 and
                int(percent)==(100 if stock else 120) and int(changed)==int(not stock)):
            print(f'PASS {path}: {len(expected)} decoded members, fog site {site} output {render}, inverse {inverse}')
            return {'members':sorted(expected),'fog_render':float(render),'fog_inverse':float(inverse),
                    'normal_exit':'Exit (0)' in log,'preset':'original' if stock else 'desktop'}
    raise ValueError('No matching live fog vector in run')


def check_captures(path,stock):
    results={}
    target=2000 if stock else 3000
    pattern=re.compile(r'^ +vs c19 3 (\d+) (\d+) ([\d.eE+\-]+)$',re.M)
    for frame in sorted((path.parent/'captures').glob('frame_*/draws.txt')):
        n=0
        for clip,span,inv in pattern.findall(frame.read_text(encoding='ascii',errors='replace')):
            if int(clip)==target and int(span)==target-3 and abs(float(inv)-1/(target-3))<1e-9:
                n+=1
        if n:results[frame.parent.name]=n
    if not results:raise ValueError(f'No full GPU captures with near=3, far={target}, span and inverse')
    print(f'PASS GPU projection 3..{target}: {sum(results.values())} copies across {len(results)} captures')
    return {'clip_near':3,'clip_far':target,'draw_constants':results}


def check_buildings(path):
    log=path.read_text(encoding='utf-8',errors='replace')
    if 'unexpected building model' in log:raise ValueError('Unexpected visual/bounds model pair')
    if 'shared building pairs=57' not in log:raise ValueError('Incomplete shared building set')
    observed=re.findall(r'upgraded building #(\d+) render=([\dA-F]{8}) bounds=([\dA-F]{8})',log)
    if not observed:raise ValueError('No upgraded building in the renderer')
    table=Path(__file__).with_name('distance_models.inc').read_text(encoding='utf-8')
    pairs=set(re.findall(r'\{0x([\da-f]{8})u,0x([\da-f]{8})u,',table))
    for _,high,low in observed:
        if (low.lower(),high.lower()) not in pairs:raise ValueError('Model outside confirmed map')
    n=max(int(k) for k,_,_ in observed)
    print(f'PASS shared building pairs 57, at least {n} registered building visuals with original bounds')
    return {'eligible_pairs':57,'registered_min':n}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--log',required=True,type=Path)
    parser.add_argument('--stock',action='store_true')
    parser.add_argument('--captures',action='store_true')
    parser.add_argument('--buildings',action='store_true')
    parser.add_argument('--report',type=Path)
    args=parser.parse_args()
    report=check_log(args.log,args.stock)
    if args.captures:report.update(check_captures(args.log,args.stock))
    if args.buildings:report.update(check_buildings(args.log))
    if args.report:
        if args.report.suffix!='.json' or args.log.parent in args.report.resolve().parents:
            raise ValueError('Specify a private JSON report outside the game folder')
        args.report.write_text(json.dumps(report,indent=2),encoding='utf-8')
