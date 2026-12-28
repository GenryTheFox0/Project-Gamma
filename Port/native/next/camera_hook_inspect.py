"""Read the locally generated USA functions and their compiled veneer map.
Writes no game state. Intended for offline camera and projection review.
"""
from pathlib import Path
import struct
import re
from collections import defaultdict
from functools import lru_cache

NATIVE=Path(__file__).resolve().parents[1]
ROOT=NATIVE.parents[1]
TREE=ROOT/'source/xexrecomp_port/generated/game'
DATA=(ROOT/'Beta4/QA/StaticCity/GammaResources/Gamma-PC.gdat').read_bytes()
assert DATA[:4]==b'GAM4'
first=0x82110000;end=0x8219F920
targets=struct.unpack_from(f'<{(end-first)//16}I',DATA,14*4+24)
def dest(value):
    if first<=value<end and value%16==0:return targets[(value-first)//16]
    return value
def u32(i):return struct.unpack_from('<I',DATA,i)[0]
i=14*4+24+(end-first)//4
libraries=u32(i);i+=4
for _ in range(libraries):
    i+=4+u32(i);i+=4+u32(i)*8
assets=u32(i);i+=4
for _ in range(assets):i+=12+u32(i)
n=u32(i);i+=4
ranges=[]
for _ in range(n):
    base,length=struct.unpack_from('<2I',DATA,i);i+=8
    ranges.append((base,base+length,i));i+=length
def addr(a):
    for start,stop,offset in ranges:
        if start<=a<stop:return offset+a-start
    raise KeyError(hex(a))
def peek(a,n=4):
    p=addr(a);return DATA[p:p+n]
def word(a):return struct.unpack('>I',peek(a))[0]
def number(a):return struct.unpack('>f',peek(a))[0]
def string(a):return peek(a,160).split(b'\0')[0]
def words(a,n):return [f'{word(a+4*i):08X}' for i in range(n)]
def pointers(a):
    group=struct.pack('>I',a)
    for start,stop,offset in ranges:
        p=DATA.find(group,offset,offset+stop-start)
        while p>=0:
            yield start+p-offset
            p=DATA.find(group,p+1,offset+stop-start)
@lru_cache(maxsize=24)
def unit(i):return (TREE/f'ppc_recomp.{i}.cpp').read_text(encoding="utf-8-sig")
@lru_cache(maxsize=32)
def methods(i):
    data=unit(i)
    return {int(m[1],16):(m.start(),data.index('\n}',m.end())) for m in re.finditer(r'PPC_(?:UNOPTIMISED_)?FUNC\(__imp__sub_([A-F0-9]{8})\) \{',data)}
def method(a,i=None):
    if i is None:
        i=round((a-0x821B0000)/0x1C000)
        choices=sorted(range(128),key=lambda j:abs(j-i))
        i=next((k for k in choices if a in methods(k)),None)
    if i is None:raise KeyError(hex(a))
    p,q=methods(i)[a]
    return unit(i)[p:q]
def assembly(a,i=None):
    for m in re.finditer(r'// ([0-9A-F]{8}) ([^\n]+)',method(a,i)):
        op=m[2]
        if op.startswith(('bl 0x','b 0x')):
            d=int(op.split()[1],16);t=dest(d)
            if t!=d:op+=f' => {t:08X}'
        yield int(m[1],16),op
def show(a,i=None,s=0,e=0xffffffff,pattern=''):
    for pc,op in assembly(a,i):
        if s<=pc<=e and (not pattern or re.search(pattern,op)): print(f'{pc:08X} {op}')
def list_functions(i,start=0,end=0xffffffff,pattern=''):
    for a in methods(i):
        if start<=a<=end:
            inst=list(assembly(a,i))
            if pattern and not any(re.search(pattern,op) for _,op in inst):continue
            calls=[op.split()[-1][-8:] for p,op in inst if op.startswith('bl ')]
            print(f'{a:08X} {len(inst):4}',*calls[:25])
def graph(cache):
    # Units can contain several small local copies of the same callee.
    # Record only the public body for each compiled method.
    cache=Path(cache)
    if not cache.exists():
        links=bytearray()
        for i in range(128):
            data=unit(i)
            for a,(start,stop) in methods(i).items():
                links.extend(struct.pack('<IIII',i,a,a,0))
                for m in re.finditer(r'// ([A-F0-9]{8}) bl? 0x([A-F0-9]{8})',data[start:stop]):
                    pc=int(m[1],16);t=dest(int(m[2],16))
                    if t!=a:links.extend(struct.pack('<IIII',i,a,pc,t))
        cache.write_bytes(links)
    uses=defaultdict(list);owners={}
    for i,a,pc,t in struct.iter_unpack('<IIII',cache.read_bytes()):
        owners[a]=i
        if t:uses[t].append((i,a,pc))
    return uses,owners
