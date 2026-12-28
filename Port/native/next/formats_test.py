"""CPU-only differential check; no game launch, GPU device or installed files."""
import ctypes
import os
import sys

sys.dont_write_bytecode=True
if __name__=='__main__' and os.name=='nt':
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.GetCurrentProcess.restype=ctypes.c_void_p
    process=ctypes.c_void_p(kernel.GetCurrentProcess())
    if not kernel.SetPriorityClass(process,0x40) or kernel.GetPriorityClass(process)!=0x40:
        raise RuntimeError('Cannot enter IDLE_PRIORITY_CLASS')

import argparse
from pathlib import Path
import struct
import subprocess as sp
import tempfile
import shutil
import json
from formats import adapt

here=Path(__file__).resolve().parent
native=here.parent
root=native.parents[1]
sdk=root/'build/_deps/hulk_xex_sdk-src/runtime'
bank=native.parent/'QA/StaticCity/assets/data/xenon'
idle=getattr(sp,'IDLE_PRIORITY_CLASS',0)


def source(p):
    return Path(p).read_text(encoding='utf-8-sig')


def one(s,a,b):
    if s.count(a)!=1:raise RuntimeError('Unexpected integration point '+a)
    return s.replace(a,b)


def part(s,a,b):
    i=s.index(a)
    return s[i:s.index(b,i)]


def entries():
    info=(bank/'index.ind').read_bytes()
    ids=struct.unpack_from('>53I',info,4)
    for i in range(0,52,2):
        k,begin,end=ids[i:i+3]
        name=info[k:begin].split(b'\0')[0].decode('ascii')
        if name not in ('Models','Textures'):continue
        n=abs(struct.unpack_from('>i',info,begin)[0])
        for j in range(n):
            key,=struct.unpack_from('>I',info,begin+4+j*4)
            off=begin+4+4*n+j*12
            if off+12>end:raise ValueError('bad asset index')
            p,size,kind=struct.unpack_from('>III',info,off)
            yield name,key,p,size


def samples(folder):
    # Five authored fields, stride 32. Match the declaration, both payload
    # lengths and every referenced vertex before using data as geometry.
    desc=bytes.fromhex('0520000200000c10060010100300142e05001c000501')
    models=[e for e in entries() if e[0]=='Models' and 300<e[3]<130000][:128]
    groups=vertices=indices=0
    with (bank/'MODELS.ARC').open('rb') as raw,(folder/'geometry.bin').open('wb') as out:
        for _,key,p,z in models:
            raw.seek(p)
            block=raw.read(z)
            i=block.find(desc)
            while i!=-1:
                b=i+len(desc)
                i=block.find(desc,i+1)
                if b+8>z:continue
                ic,vc=struct.unpack_from('>II',block,b)
                start=b+8
                vert=start+2*ic
                end=vert+vc*32
                if not (ic and ic%3==0 and 0<vc<65535 and end<=len(block)):continue
                if max(struct.unpack_from(f'>{ic}H',block,start))>=vc:continue
                out.write(struct.pack('<III',key,ic,vc))
                out.write(block[start:end])
                groups+=1;vertices+=vc;indices+=ic
    if groups<100 or vertices<10000:raise ValueError('Insufficient model records')
    found={}
    with (bank/'TEXTURES.ARC').open('rb') as raw,(folder/'images.bin').open('wb') as out:
        for name,key,p,z in entries():
            if name!='Textures' or not 4096<z<=0x200000:continue
            raw.seek(p)
            header=raw.read(128)
            if not header.startswith(b'LFXT') or b'\0' not in header[4:]:continue
            b=header.index(0,4)+1
            if b+30>len(header):continue
            w,h,_,levels,size=struct.unpack_from('>5I',header,b+1)
            if levels!=1 or z!=b+30+size+52 or w>4096 or h>4096:continue
            raw.seek(p+z-24)
            words=struct.unpack('>6I',raw.read(24))
            fmt=words[1]&63
            if words[1]>>12 or fmt not in (2,6,10,18,19,20,49) or found.get(fmt,0)>=4:continue
            if (words[2]&8191)+1!=w or ((words[2]>>13)&8191)+1!=h:continue
            raw.seek(p+b+30)
            payload=raw.read(size)
            if len(payload)!=size:raise ValueError('short texture')
            out.write(struct.pack('<8I',key,size,*words));out.write(payload)
            found[fmt]=found.get(fmt,0)+1
            if sum(found.values())>=16:break
    if 6 not in found or not (18 in found or 20 in found):raise ValueError('Missing expected texture layouts')
    print(f'Project samples: {groups} validated model groups, {vertices} vertices, {indices} indices, texture formats {found}',flush=True)


def exercise(old,new,folder):
    code=r'''
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <d3d12.h>
#include <algorithm>
#include <array>
#include <atomic>
#include <bit>
#include <cassert>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <memory>
#include <random>
#include <utility>
#include <vector>
#include "gpu/backend.h"
'''
    code+=source(sdk/'gpu/xenos_format.cpp')
    code+=source(here/'formats_data.inc')
    code+='''
namespace gamma_formats {
constexpr bool trace=false;
std::atomic<uint64_t> vertexBytes,vertexHits,indices16,indexHits;
}
using namespace gpu;
constexpr uint32_t kKeptUploads=4096,kRootFetch=0;
#define LOGR(...) ((void)0)
'''
    code+=part(new,'struct KeptVertices {','// nothing wrote the kept stream')
    code+=part(new,'struct KeptIndices {','struct Query {')
    code+=part(old,'struct IndexRange {','// the title\'s indices straight')
    code+=part(old,'void CopyRows(','// each level of each face')
    code+=r'''
bool Unwritten(KeptVertices&){return false;}
void WatchKept(KeptVertices&,const uint8_t*,uint64_t){}
struct List {
    D3D12_INDEX_BUFFER_VIEW view{};
    void IASetIndexBuffer(D3D12_INDEX_BUFFER_VIEW* next){ view=*next; }
};
struct Alloc {uint8_t* cpu;uint64_t offset;const ID3D12Resource* res;uint64_t gpu;};
struct D3D12Backend {
    std::vector<uint8_t> heap=std::vector<uint8_t>(4u<<20);
    size_t cursor=0;
    List api;List* cl=&api;
    uint64_t frame_=1,upload_epoch=1;
    const ID3D12Resource* vertex_chunk=nullptr;
    std::vector<KeptVertices> kept_vertices=std::vector<KeptVertices>(kKeptUploads);
    std::vector<KeptIndices> kept_indices=std::vector<KeptIndices>(kKeptUploads);
    std::vector<VertexFetchConstant> stream_consts;
    std::vector<std::pair<gamma_formats::StreamKey,uint32_t>> stream_copies;
    D3D12Backend& L(){return *this;}
    Alloc Upload(size_t bytes,size_t alignment){
        auto at=(cursor+alignment-1)&~(alignment-1);
        cursor=at+bytes;
        assert(cursor<=heap.size());
        return {heap.data()+at,at,nullptr,at};
    }
    uint64_t HeldConstants(uint32_t,const void*,uint32_t){return cursor;}
    bool UploadDirectIndices(const DrawArgs&,uint32_t&,uint32_t&);
    uint64_t UploadStreams(const DrawArgs&,const ShaderInfo&,uint32_t,uint32_t);
};
'''
    code+=part(new,'bool D3D12Backend::UploadDirectIndices(', '// indices into the upload ring')
    code+=part(new,'D3D12_GPU_VIRTUAL_ADDRESS D3D12Backend::UploadStreams(', '// float constants come big endian')
    code+=r'''
uint32_t expectedWord(const uint8_t* p,uint32_t e){
    uint32_t v;std::memcpy(&v,p,4);
    // Exact Swap() used by VertexFetch in the title's generated HLSL.
    if(e==1)return ((v&0x00ff00ffu)<<8)|((v>>8)&0x00ff00ffu);
    if(e==2)return (v<<24)|((v&0xff00u)<<8)|((v>>8)&0xff00u)|(v>>24);
    if(e==3)return (v<<16)|(v>>16);
    return v;
}

void geometry(){
    std::ifstream in("geometry.bin",std::ios::binary);
    D3D12Backend backend;
    std::vector<uint32_t> original;
    uint64_t seen=0,totalWords=0,totalIndices=0;
    uint32_t h[3];
    while(in.read(reinterpret_cast<char*>(h),sizeof(h))){
        const auto ic=h[1],vc=h[2];
        std::vector<uint8_t> bytes(1+ic*2+vc*32);
        assert(in.read(reinterpret_cast<char*>(bytes.data()+1),bytes.size()-1));
        auto vi=bytes.data()+1;auto vv=vi+ic*2;
        original.resize(ic);
        const auto old=CopyIndices16(vi,ic,true,original.data());
        backend.cursor=0;++backend.upload_epoch;
        DrawArgs a{};a.count=ic;a.indices=vi;a.index_endian=1;a.prim=kPrimTriangleList;a.fenced=true;
        uint32_t lo=0,hi=0;
        assert(backend.UploadDirectIndices(a,lo,hi));
        assert(lo==old.min && hi==old.max && hi<vc);
        const auto& view=backend.api.view;
        assert(view.Format==DXGI_FORMAT_R16_UINT && view.SizeInBytes==ic*2u);
        for(unsigned i=0;i<ic;++i){
            uint16_t x;
            std::memcpy(&x,backend.heap.data()+view.BufferLocation+i*2,2);
            assert(x==original[i]);
        }
        auto endIndices=backend.cursor;
        assert(backend.UploadDirectIndices(a,lo,hi) && backend.cursor==endIndices);
        a.prim=kPrimTriangleStrip;
        assert(backend.UploadDirectIndices(a,lo,hi) && view.Format==DXGI_FORMAT_R32_UINT);
        assert(!std::memcmp(backend.heap.data()+view.BufferLocation,original.data(),ic*4));
        StreamFetch streams[4]{};
        ShaderInfo shader;
        shader.fetches.resize(4);
        for(unsigned e=0;e<4;++e){
            auto& sf=streams[e];sf.data=vv;sf.size=vc*32;sf.endian=e;
            sf.fetch.stride=32;sf.fetch.address=0;sf.fetch.format=57;
        }
        a.streams=streams;
        backend.UploadStreams(a,shader,lo,hi);
        for(unsigned e=0;e<4;++e){
            auto& f=backend.stream_consts[e];
            assert(f.format==57 && f.stride==32);
            for(unsigned pos=lo*32;pos<(hi+1)*32;pos+=4){
                auto* data=backend.heap.data()+uint32_t(f.address+pos);
                assert(expectedWord(data,0)==expectedWord(vv+pos,e));
                ++totalWords;
            }
        }
        auto cacheAt=backend.cursor;
        backend.UploadStreams(a,shader,lo,hi);
        assert(backend.cursor==cacheAt);
        ++seen;totalIndices+=ic;
    }
    assert(seen>=100);
    std::printf("PASS project geometry: %llu GPU words, %llu R16 indices, escaped strip R32 and reuse\n",totalWords,totalIndices);
    const uint8_t cuts[]={0,1,0xff,0xff,0,2};
    DrawArgs a{};a.count=3;a.indices=cuts;a.prim=kPrimTriangleList;a.index_endian=1;
    uint32_t low,high;
    assert(backend.UploadDirectIndices(a,low,high));
    assert(backend.api.view.Format==DXGI_FORMAT_R32_UINT && low==1 && high==2);
    StreamFetch unaligned{};unaligned.data=cuts;unaligned.endian=2;unaligned.fetch.address=2;
    assert(!gamma_formats::vertexOrder(unaligned));
}

uint64_t compared=0;
void verifyPlane(const std::vector<uint8_t>& input,const xenos::TextureFetch& t,const xenos::Level& level,
                 unsigned slice,unsigned plane){
    std::vector<uint8_t> packed;
    uint32_t pitch=0;
    xenos::LoadLevel(input.data(),t,level,slice,packed,pitch);
    const auto& info=xenos::Info(t.format);
    const unsigned rows=(level.height+info.block-1)/info.block;
    D3D12_PLACED_SUBRESOURCE_FOOTPRINT fp{};
    const auto rowPitch=(pitch+255u)&~255u;
    fp.Footprint.RowPitch=rowPitch;
    size_t bytes=(size_t(plane+1)*rows-1)*rowPitch+pitch;
    std::vector<uint8_t> actual(bytes+64,0xa7),expected=actual;
    CopyRows(packed,pitch,fp,rows,pitch,plane,expected.data()+17);
    bool direct=gamma_formats::texturePlane(input.data(),t,level,slice,plane,rowPitch,rows,pitch,bytes,actual.data()+17);
    if(!direct || actual!=expected){
        auto at=std::mismatch(expected.begin(),expected.end(),actual.begin()).first-expected.begin();
        std::fprintf(stderr,"texture mismatch fmt=%u tile=%u swap=%u %ux%u src=(%u,%u) stride=%u at=%zu direct=%d\n",
            unsigned(t.format),t.tiled,unsigned(t.endian),level.width,level.height,level.x,level.y,pitch,at,direct);
        std::exit(2);
    }
    assert(!gamma_formats::texturePlane(input.data(),t,level,slice,plane,rowPitch,rows,pitch,bytes-1,actual.data()+17));
    compared+=packed.size();
}


void additional(){
    std::mt19937 rng(1037);
    std::vector<uint8_t> in(4200),dst(4200);
    for(auto& x:in)x=uint8_t(rng());
    // Compare the old per-word upload of float/boolean blocks, including
    // unaligned source addresses, tails and fail-safe destinations.
    for(unsigned n=0;n<1024;++n){
        const unsigned length=4*n;
        std::fill(dst.begin(),dst.end(),0xa5);
        gamma_formats::copySpan<2>(dst.data()+3,in.data()+1,length);
        for(unsigned j=0;j<length;j+=4)
            assert(expectedWord(dst.data()+3+j,0)==expectedWord(in.data()+1+j,2));
        assert(dst[2]==0xa5 && dst[3+length]==0xa5);
    }
    D3D12Backend backend;
    std::array<uint32_t,1024> expected{};
    for(unsigned i=0;i<4;i++){
        for(unsigned n=1;n<984;n+=11){
            backend.cursor=0;++backend.upload_epoch;
            DrawArgs a{};a.count=n;a.indices=in.data()+1;a.index_endian=i;a.index32=true;
            const auto baseline=CopyIndices32(a.indices,n,xenos::Endian(i),expected.data());
            uint32_t low,high;
            const bool ok=backend.UploadDirectIndices(a,low,high);
            assert(ok==(baseline.min<=baseline.max));
            if(ok){
                assert(low==baseline.min && high==baseline.max);
                assert(backend.api.view.Format==DXGI_FORMAT_R32_UINT);
                assert(!std::memcmp(backend.heap.data()+backend.api.view.BufferLocation,expected.data(),4*n));
            }
        }
    }
    // A computed attribute can read anywhere in its stream. A nonzero
    // first offset is accounted for in the binding and cache reuse key.
    ShaderInfo shader;shader.fetches.resize(1);shader.fetches[0].anywhere=true;
    StreamFetch sf{};sf.data=in.data()+1;sf.first=64;sf.size=64+4096;sf.fetch.address=4;sf.fetch.stride=32;
    DrawArgs a{};a.streams=&sf;a.fenced=true;a.base_vertex=-8;
    backend.cursor=0;++backend.upload_epoch;
    for(unsigned e=0;e<4;++e){
        sf.endian=e;
        backend.UploadStreams(a,shader,0,17);
        const auto& f=backend.stream_consts[0];
        for(unsigned j=0;j<4096;j+=4)
            assert(expectedWord(backend.heap.data()+uint32_t(f.address-4+sf.first+j),0)==expectedWord(sf.data+j,e));
        auto at=backend.cursor;
        backend.UploadStreams(a,shader,0,17);
        assert(at==backend.cursor);
        ++backend.upload_epoch;
        backend.UploadStreams(a,shader,0,17);
        assert(at<backend.cursor);
    }
    std::puts("PASS constants, R32/index byte orders, nonzero offsets, computed fetches and upload epochs");
}

void textures(){
    std::ifstream in("images.bin",std::ios::binary);uint32_t h[8];
    unsigned count=0;
    while(in.read(reinterpret_cast<char*>(h),sizeof(h))){
        std::vector<uint8_t> data(h[1]);
        assert(in.read(reinterpret_cast<char*>(data.data()),data.size()));
        auto texture=xenos::DecodeTextureFetch(h+2);
        auto level=xenos::Levels(texture).front();
        assert(level.address==0 && level.face_stride<=data.size());
        verifyPlane(data,texture,level,0,0);
        ++count;
    }
    assert(count>=2);
    std::printf("PASS project textures: %u records, %llu identical bytes including native D3D12 row padding checks\n",count,compared);
    std::mt19937 rng(6534);
    std::vector<uint8_t> random(8u<<20);
    for(auto& c:random)c=uint8_t(rng());
    unsigned checks=0;
    for(unsigned format:{2u,6u,10u,18u,19u,20u,26u,38u,49u}){
        if(xenos::Info(xenos::TexFormat(format)).convert!=xenos::Convert::None)continue;
        for(unsigned endian=0;endian<4;++endian)
        for(unsigned tile=0;tile<2;++tile)
        for(unsigned k=0;k<32;++k){
            xenos::TextureFetch t{};
            t.width=1+rng()%135;t.height=1+rng()%93;
            t.pitch=192;t.tiled=tile;t.endian=xenos::Endian(endian);t.format=xenos::TexFormat(format);
            auto level=xenos::Levels(t).front();
            level.rows_blocks+=32;level.x=k%8;level.y=k%5;
            level.face_stride=1024u*1024;
            verifyPlane(random,t,level,k%3,k%3);
            ++checks;
        }
    }
    std::printf("PASS %u tile/order/pitch/slice combinations, total bytes checked=%llu\n",checks,compared);
}
int main(){geometry();additional();textures();}
'''
    exe=folder/'formats_test.exe'
    clang=shutil.which('clang++.exe') or r'C:\Program Files\LLVM\bin\clang++.exe'
    sp.run([clang,'-std=c++20','-O2','-march=x86-64-v2','-D_CRT_SECURE_NO_WARNINGS','-fuse-ld=lld',
            '-I',sdk,'-I',sdk/'gpu','-x','c++','-','-o',exe],input=code.encode(),
            cwd=folder,creationflags=idle,check=True)
    sp.run([exe],cwd=folder,creationflags=idle,check=True,timeout=60)


def syntax(new,folder):
    plan=json.loads(sp.check_output(['ninja','-C',root/'build','-t','compdb','-x'],creationflags=idle))
    [entry]=[p for p in plan if 'HulkXexNative.dir/' in p['output'] and p['output'].endswith('/gpu/d3d12.cpp.obj')]
    cc=entry['command'].split(' -MD -MT ')[0].split()
    for path in (native/'base',native,native/'ui',native/'base/ui',native/'base/mods',sdk/'gpu'):
        cc.extend(['-I',path])
    path=folder/'formats_d3d12.cpp'
    path.write_text(new,encoding='utf-8')
    sp.run(cc+['-DNOMINMAX','-fsyntax-only',path],creationflags=idle,cwd=folder,check=True)
    print('PASS D3D12 syntax on the current project plan',flush=True)


if __name__=='__main__':
    args=argparse.ArgumentParser()
    args.add_argument('--syntax',action='store_true')
    cli=args.parse_args()
    with tempfile.TemporaryDirectory(prefix='formats_qa_',dir=here) as path:
        folder=Path(path)
        os.environ['TEMP']=os.environ['TMP']=str(folder)
        old=source(native/'out/d3d12.cpp')
        new=adapt(native,source,one,old)
        samples(folder)
        exercise(old,new,folder)
        if cli.syntax:syntax(new,folder)
