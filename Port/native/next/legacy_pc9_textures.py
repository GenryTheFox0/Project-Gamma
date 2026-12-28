"""Read selected immutable, single-level game textures for the D3D9 material test."""
import struct
import math
from pathlib import Path

# Exercise 2D and cube data, packed tails, DXT1/5, R8 and BGRA swizzle.
# Their combination is a binding test, not a reconstruction of a scene.
SAMPLES = ('a_brick_n','fx_cloud_perlin','system_normalmap','fx_cloudsalphanormal_dna',
           'system_reticle','system_white','irridiance_sunset_e','ch_enclave_leader_male_02_e',
           'system_black','irridiancetest_cloudy_e','ui_macromap_icons_subway_da',
           'ui_feat_open_icons_da','e_cityskyline_test_r')


def extract(bank,work):
    index=(bank/'index.ind').read_bytes()
    groups=struct.unpack_from('>53I',index,4)
    start,=(groups[i+1] for i in range(0,52,2)
             if index[groups[i]:groups[i+1]].split(b'\0')[0]==b'Textures')
    count=abs(struct.unpack_from('>i',index,start)[0])
    found={}
    with (bank/'TEXTURES.ARC').open('rb') as arc:
        for i in range(count):
            off,n,_=struct.unpack_from('>III',index,start+4+4*count+12*i)
            if not 4096<n<0x200000:continue
            arc.seek(off)
            header=arc.read(160)
            if not header.startswith(b'LFXT') or b'\0' not in header[4:]:continue
            end=header.index(0,4)+1
            name=header[4:end-1].decode('ascii',errors='replace')
            if name not in SAMPLES:continue
            width,height,_,levels,size=struct.unpack_from('>5I',header,end+1)
            assert levels==1 and end+30+size+52==n and name not in found
            arc.seek(off+n-24)
            tex=struct.unpack('>6I',arc.read(24))
            assert tex[1]>>12==0 and ((tex[0]>>2)&255) in (0,63)
            assert 0<width<=4096 and 0<height<=4096 and (tex[1]&63) in (2,6,18,20)
            arc.seek(off+end+30)
            payload=arc.read(size)
            if len(payload)!=size:raise ValueError('Short texture data')
            found[name]=struct.pack('<7I',size,*tex)+payload
    if len(found)!=len(SAMPLES):raise ValueError('Incomplete texture corpus')
    (work/'test-textures.bin').write_bytes(b''.join(found[name] for name in SAMPLES))
    print('Local texture records',len(found),'source bytes',sum(len(v)-28 for v in found.values()))
    models,=(groups[i+1] for i in range(0,52,2)
             if index[groups[i]:groups[i+1]].split(b'\0')[0]==b'Models')
    count=abs(struct.unpack_from('>i',index,models)[0])
    start,n,_=struct.unpack_from('>III',index,models+4+4*count+12*17)
    with (bank/'MODELS.ARC').open('rb') as arc:
        arc.seek(start)
        data=arc.read(n)
    assert data[6:].startswith(b'bldg_city_columbiabldg4_lod3\0')
    desc=bytes.fromhex('0624000200000c10060010100300142e05001c100a0020000501')
    pos=data.index(desc)+len(desc)
    indices,vertices=struct.unpack_from('>II',data,pos)
    assert (indices,vertices)==(1443,817)
    pos+=8
    assert max(struct.unpack_from(f'>{indices}H',data,pos))<vertices
    first=pos+2*indices
    locations=[struct.unpack_from('>3f',data,first+36*i) for i in range(vertices)]
    assert all(math.isfinite(x) for v in locations for x in v)
    bounds=[x for axis in zip(*locations) for x in (min(axis),max(axis))]
    assert all(1.0<hi-lo<128.0 for lo,hi in zip(bounds[::2],bounds[1::2]))
    (work/'test-mesh.bin').write_bytes(struct.pack('<II6f',indices,vertices,*bounds)+data[pos:first+36*vertices])
    print('Local geometry',vertices,'positions',indices,'16-bit indices')


if __name__=='__main__':
    import sys
    extract(Path(sys.argv[1]),Path(sys.argv[2]))
