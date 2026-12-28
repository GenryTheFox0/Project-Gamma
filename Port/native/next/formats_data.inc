// Input byte order is a property of the upload, never a property of a
// converted vertex already in a D3D12 heap. x86-64-v2 is the title baseline.
#include <tmmintrin.h>
#include <smmintrin.h>
namespace gamma_formats {
struct StreamKey {
    const uint8_t* data;
    uint32_t stride, order;
    bool operator==(const StreamKey&) const = default;
};

inline uint32_t vertexOrder(const gpu::StreamFetch& s) {
    // The title reads words at address + index*stride. Swapping complete
    // words is equivalent only if every possible load starts on one.
    if(!s.data || s.endian>3 || (s.fetch.format & 0x300u) ||
       ((s.fetch.address | s.fetch.stride | s.first | s.size) & 3u))return 0;
    return s.endian;
}

template<unsigned Order>
inline __m128i reverseWords(__m128i data){
    if constexpr(Order==1)return _mm_shuffle_epi8(data,_mm_setr_epi8(1,0,3,2,5,4,7,6,9,8,11,10,13,12,15,14));
    if constexpr(Order==2)return _mm_shuffle_epi8(data,_mm_setr_epi8(3,2,1,0,7,6,5,4,11,10,9,8,15,14,13,12));
    if constexpr(Order==3)return _mm_shuffle_epi8(data,_mm_setr_epi8(2,3,0,1,6,7,4,5,10,11,8,9,14,15,12,13));
    return data;
}

template<unsigned Order>
inline void copySpan(uint8_t* out,const uint8_t* src,size_t size){
    if constexpr(Order==0){std::memcpy(out,src,size);return;}
    // No read-modify-write on the write-combined upload heap.
    for(;size>=16;size-=16,src+=16,out+=16){
        const auto lane=_mm_loadu_si128(reinterpret_cast<const __m128i*>(src));
        _mm_storeu_si128(reinterpret_cast<__m128i*>(out),reverseWords<Order>(lane));
    }
    for(;size>=4;size-=4,src+=4,out+=4){
        uint32_t v;
        std::memcpy(&v,src,4);
        if constexpr(Order==1)v=((v&0x00ff00ffu)<<8)|((v&0xff00ff00u)>>8);
        if constexpr(Order==2)v=__builtin_bswap32(v);
        if constexpr(Order==3)v=std::rotl(v,16);
        std::memcpy(out,&v,4);
    }
    if constexpr(Order==1){
        if(size>=2){out[0]=src[1];out[1]=src[0];src+=2;out+=2;size-=2;}
    }
    if(size)std::memcpy(out,src,size);
}

inline void upload(uint8_t* out,const uint8_t* src,size_t size,uint32_t order){
    switch(order){
        case 1:return copySpan<1>(out,src,size);
        case 2:return copySpan<2>(out,src,size);
        case 3:return copySpan<3>(out,src,size);
        default:return copySpan<0>(out,src,size);
    }
}

// Lists may remain 16-bit. Strip restart and the title's 0xffff escape
// must go through its original widening code and original strip-cut PSO.
inline bool narrowList(const gpu::DrawArgs& d){
    return d.indices && !d.index32 && d.count && d.index_endian<=1 &&
        (d.prim==gpu::kPrimTriangleList || d.prim==gpu::kPrimLineList || d.prim==gpu::kPrimPointList);
}

template<bool Swap>
bool indexRange(const uint8_t* src,uint32_t count,uint32_t& low,uint32_t& high){
    if(!src || !count)return false;
    __m128i mn=_mm_set1_epi16(-1),mx=_mm_setzero_si128();
    for(;count>=8;count-=8,src+=16){
        auto v=_mm_loadu_si128(reinterpret_cast<const __m128i*>(src));
        if constexpr(Swap)v=reverseWords<1>(v);
        mn=_mm_min_epu16(mn,v);mx=_mm_max_epu16(mx,v);
    }
    unsigned lo=_mm_extract_epi16(_mm_minpos_epu16(mn),0);
    unsigned hi=65535u-_mm_extract_epi16(_mm_minpos_epu16(_mm_xor_si128(mx,_mm_set1_epi16(-1))),0);
    for(;count;--count,src+=2){
        uint16_t x;
        std::memcpy(&x,src,2);
        if constexpr(Swap)x=__builtin_bswap16(x);
        lo=std::min(lo,unsigned(x));hi=std::max(hi,unsigned(x));
    }
    if(hi==65535)return false;
    low=lo;high=hi;return true;
}

// A macro tile has 32x32 blocks. One- and two-byte blocks interleave
// adjacent macro tiles within a 4 KB group. Precompute all phases in the
// group once from the SDK mapping, then walk contiguous row segments.
template<unsigned Bytes>
struct TileLayout {
    static constexpr unsigned phases=Bytes<4 ? 4/Bytes : 1;
    static constexpr unsigned run=Bytes<2 ? 8 : 16/Bytes;
    static constexpr unsigned shift=std::countr_zero(Bytes);
    std::array<uint16_t,1024*phases> offsets{};
    TileLayout(){
        for(unsigned phase=0;phase<phases;++phase)
            for(unsigned y=0;y<32;++y)
                for(unsigned x=0;x<32;++x)
                    offsets[(phase*32+y)*32+x]=uint16_t(xenos::TiledOffset2D(x+32*phase,y,128,shift)*Bytes);
    }
};

template<unsigned Bytes,unsigned Order>
void tiled(const uint8_t* source,const xenos::Level& level,uint8_t* dst,uint32_t rowPitch,
           unsigned columns,unsigned rows){
    static const TileLayout<Bytes> map;
    constexpr auto mask=TileLayout<Bytes>::phases-1;
    constexpr auto group=TileLayout<Bytes>::run;
    const auto tilesAcross=(level.pitch_blocks+31u)/32u;
    for(unsigned row=0;row<rows;row++,dst+=rowPitch){
        auto y=row+level.y;
        size_t baseTile=size_t(y>>5)*tilesAcross;
        for(unsigned col=0;col<columns;){
            auto x=col+level.x;
            const size_t tile=baseTile+(x>>5);
            const size_t groupStart=(tile&~size_t(mask))*1024u*Bytes;
            const auto idx=(unsigned(tile&mask)*32u+(y&31u))*32u+(x&31u);
            const uint8_t* src=source+groupStart+map.offsets[idx];
            const unsigned take=std::min(columns-col,group-(x&(group-1)));
            auto* out=dst+size_t(col)*Bytes;
            if constexpr(group*Bytes==16){
                if(take==group){
                    const auto v=_mm_loadu_si128(reinterpret_cast<const __m128i*>(src));
                    _mm_storeu_si128(reinterpret_cast<__m128i*>(out),reverseWords<Order>(v));
                }else copySpan<Order>(out,src,take*Bytes);
            }else copySpan<Order>(out,src,take*Bytes);
            col+=take;
        }
    }
}

template<unsigned Bytes>
void preparePlane(const uint8_t* source,const xenos::Level& level,uint8_t* dst,uint32_t pitch,
                  uint32_t columns,uint32_t rows,bool tile,uint32_t order){
    // LoadLevel swaps within a block when it is narrower than one swap
    // unit. Such a partial unit is unchanged, even for adjacent blocks.
    if(Bytes<(order==1?2u:4u))order=0;
    if(!tile){
        const size_t rowBytes=size_t(level.pitch_blocks)*Bytes;
        source+=(size_t(level.y)*level.pitch_blocks+level.x)*Bytes;
        for(unsigned row=0;row<rows;++row,source+=rowBytes,dst+=pitch)
            upload(dst,source,size_t(columns)*Bytes,order);
        return;
    }
    switch(order){
        case 1:return tiled<Bytes,1>(source,level,dst,pitch,columns,rows);
        case 2:return tiled<Bytes,2>(source,level,dst,pitch,columns,rows);
        case 3:return tiled<Bytes,3>(source,level,dst,pitch,columns,rows);
        default:return tiled<Bytes,0>(source,level,dst,pitch,columns,rows);
    }
}

inline bool texturePlane(const uint8_t* guest,const xenos::TextureFetch& t,const xenos::Level& l,
                         uint32_t slice,uint32_t plane,uint32_t rowPitch,uint32_t rowCount,
                         uint64_t rowSize,uint64_t total,uint8_t* out){
    const auto& fi=xenos::Info(t.format);
    if(!guest || !out || !l.width || !l.height || fi.convert!=xenos::Convert::None ||
       fi.bytes!=fi.host_bytes || !fi.block || fi.block!=fi.host_block)return false;
    const uint32_t width=(l.width-1)/fi.block+1,rows=(l.height-1)/fi.block+1;
    if(rowCount!=rows || rowSize!=uint64_t(width)*fi.bytes || rowPitch<rowSize ||
       uint64_t(l.x)+width>l.pitch_blocks || uint64_t(l.y)+rows>l.rows_blocks)return false;
    const uint64_t planeBytes=uint64_t(rows)*rowPitch;
    if(!planeBytes || plane>total/planeBytes || (rows-1ull)*rowPitch+rowSize>total-plane*planeBytes)return false;
    const uint64_t source=uint64_t(l.address)+uint64_t(slice)*l.face_stride;
    if(source>=0x100000000ull)return false;
    const auto* src=guest+source;
    auto* dest=out+plane*planeBytes;
    auto prepare=[&]<unsigned N>(){preparePlane<N>(src,l,dest,rowPitch,width,rows,t.tiled,uint32_t(t.endian));};
    switch(fi.bytes){
        case 1:prepare.template operator()<1>();break;
        case 2:prepare.template operator()<2>();break;
        case 4:prepare.template operator()<4>();break;
        case 8:prepare.template operator()<8>();break;
        case 16:prepare.template operator()<16>();break;
        default:return false;
    }
    return true;
}
} // namespace gamma_formats
