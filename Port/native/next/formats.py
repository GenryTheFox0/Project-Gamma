"""Opt-in D3D12 data conversion after next.graphics. No change to release files."""
from pathlib import Path


def adapt(here,source,one,d12):
    folder=Path(__file__).resolve().parent
    head='#include "gpu/xenos_format.h"'
    d12=one(d12,head,head+'''
#include <array>
#include <algorithm>
#include <atomic>
#include <bit>
#include <cstdlib>
#include <cstring>
''' + source(folder/'formats_data.inc')+'''
namespace gamma_formats {
static const bool trace=[](){
    const auto* v=std::getenv("GAMMA_QA_MUTE");
    return v && *v=='1';
}();
static std::atomic<uint64_t> vertexBytes{0},vertexHits{0},indices16{0},indexHits{0},
                             texturePlanes{0},textureBytes{0},textureFallback{0};
}
''')
    # A pointer and stride can be shared by multiple declarations with
    # different endian controls. Separate them both within and across draws.
    d12=one(d12,'    uint32_t rewrites = 0;  // times in a row the title wrote it between draws: past kRewritesWatched no longer watched',
            '''    uint32_t rewrites = 0;
    uint32_t uploadOrder = 0;''')
    d12=one(d12,'std::vector<std::pair<std::pair<const uint8_t*, uint32_t>, uint32_t>> stream_copies;',
            'std::vector<std::pair<gamma_formats::StreamKey,uint32_t>> stream_copies;')
    d12=one(d12,"// the vertices the draw reads, copied raw into the upload ring; the vertex shader decodes them",
            "// Native word order for aligned D3D12 uploads. Shader formats and swizzles are unchanged.")
    d12=one(d12,'''        c.format |= sf.endian << 8;
        uint32_t stride = std::max(c.stride, 4u);
        auto key = std::make_pair(sf.data, stride);''',
            '''        const uint32_t order=gamma_formats::vertexOrder(sf);
        if(!order)c.format|=sf.endian<<8;
        const uint32_t stride=std::max(c.stride,4u);
        const gamma_formats::StreamKey key{sf.data,stride,order};''')
    d12=one(d12,'KeptSlot(tail, 0, 0)','KeptSlot(tail, order, 0)')
    d12=one(d12,'KeptSlot(sf.data, first, end)','KeptSlot(sf.data, first, end^(uint64_t(order)<<32))')
    d12=one(d12,'            bool same = range && kept.epoch == L().upload_epoch;',
            '''            range=range && kept.uploadOrder==order;
            bool same = range && kept.epoch == L().upload_epoch;''')
    d12=one(d12,'                if (held) kept.rewrites = 0;',
            '''                if (held) kept.rewrites = 0;
                if(gamma_formats::trace && order)gamma_formats::vertexHits.fetch_add(1,std::memory_order_relaxed);''')
    d12=one(d12,'                    kept.rewrites = rewrites;',
            '''                    kept.rewrites = rewrites;
                    kept.uploadOrder = order;''')
    d12=one(d12,'                if (bytes) std::memcpy(v.cpu, from, size_t(bytes));',
            '''                if(bytes){
                    gamma_formats::upload(v.cpu,from,size_t(bytes),order);
                    if(gamma_formats::trace && order)
                        gamma_formats::vertexBytes.fetch_add(bytes,std::memory_order_relaxed);
                }''')
    # A new index view is R16 only on direct list topologies with no
    # restart sentinel. All strips, fans, loops and quads retain their PSOs.
    d12=one(d12,'    uint32_t max = 0;\n};\n\nsize_t KeptSlot(',
            '    uint32_t max = 0;\n    bool compact = false;\n};\n\nsize_t KeptSlot(')
    d12=one(d12,'    uint32_t format = uint32_t(a.index32) | a.index_endian << 1;',
            '''    const bool eligible=gamma_formats::narrowList(a);
    const uint32_t format=uint32_t(a.index32)|(a.index_endian<<1)|(eligible?0x100u:0u);''')
    d12=one(d12,'        D3D12_INDEX_BUFFER_VIEW v{kept.gpu, UINT(a.count) * 4, DXGI_FORMAT_R32_UINT};',
            '''        if(gamma_formats::trace && kept.compact)
            gamma_formats::indexHits.fetch_add(1,std::memory_order_relaxed);
        D3D12_INDEX_BUFFER_VIEW v{kept.gpu,UINT(a.count)*(kept.compact?2u:4u),
                                  kept.compact?DXGI_FORMAT_R16_UINT:DXGI_FORMAT_R32_UINT};''')
    point='    Alloc ib = Upload(size_t(a.count) * 4, 4);'
    d12=one(d12,point,'''    if(eligible && (a.index_endian?gamma_formats::indexRange<true>(a.indices,a.count,min,max)
                                     :gamma_formats::indexRange<false>(a.indices,a.count,min,max))){
        const size_t bytes=size_t(a.count)*2;
        Alloc ib=Upload(bytes,4);
        gamma_formats::upload(ib.cpu,a.indices,bytes,a.index_endian);
        if(a.fenced)kept={a.indices,a.count,format,L().upload_epoch,ib.gpu,min,max,true};
        D3D12_INDEX_BUFFER_VIEW v{ib.gpu,UINT(bytes),DXGI_FORMAT_R16_UINT};
        L().cl->IASetIndexBuffer(&v);
        if(gamma_formats::trace)gamma_formats::indices16.fetch_add(a.count,std::memory_order_relaxed);
        return true;
    }
'''+point)
    # Copy native DXGI layouts directly. Preserve all decoded callbacks,
    # CPU channel expansion, special depth formats, and replacement skins.
    point='                xenos::LoadLevel(memory, t, levels[l], volume ? z : face, rows, pitch);'
    d12=one(d12,point,'''                if(!ext_ && gamma_formats::texturePlane(memory,t,levels[l],volume?z:face,z,
                                  fp.Footprint.RowPitch,row_count,row_size,total,a.cpu)){
                    if(gamma_formats::trace){
                        gamma_formats::texturePlanes.fetch_add(1,std::memory_order_relaxed);
                        gamma_formats::textureBytes.fetch_add(row_size*row_count,std::memory_order_relaxed);
                    }
                    continue;
                }
                if(gamma_formats::trace)gamma_formats::textureFallback.fetch_add(1,std::memory_order_relaxed);
'''+point)
    # Existing constant snapshots stay in their original comparison order.
    # Convert changed blocks directly from CPU memory to the GPU mapping.
    d12=one(d12,'''            for (uint32_t i = 0; i < bytes; i += 4) {
                uint32_t v = Be32(be + i);
                std::memcpy(a.cpu + i, &v, 4);
            }''','''            gamma_formats::copySpan<2>(a.cpu,be,bytes);''')
    d12=one(d12,'''                for (uint32_t i = 0; i < kBlock; i += 4) {
                    uint32_t v = Be32(be + at + i);
                    std::memcpy(a.cpu + at - start + i, &v, 4);
                }''','''                gamma_formats::copySpan<2>(a.cpu+at-start,be+at,kBlock);''')
    point='    presents_++;\n    frame_++;'
    return one(d12,point,'''    presents_++;
    if(gamma_formats::trace && (presents_==1 || presents_%600==0)){
        using namespace gamma_formats;
        LOGR("PC formats: frame=%llu vertexBytes=%llu vertexHits=%llu indices16=%llu indexHits=%llu directPlanes=%llu directBytes=%llu otherPlanes=%llu",
             uint64_t(presents_),vertexBytes.load(),vertexHits.load(),indices16.load(),indexHits.load(),
             texturePlanes.load(),textureBytes.load(),textureFallback.load());
    }
    frame_++;''')
