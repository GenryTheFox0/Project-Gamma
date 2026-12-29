// Per-handle view over complete, fingerprinted records in the installed
// game data. Localized and original Levels have different absolute offsets.
// The file and the memory-mapped view are always read-only.
#include <bit>
#include <cstdio>
#include <cstring>
#include <memory>
#include <string_view>
namespace gamma_city {
inline uint64_t fingerprint(const uint8_t* src,size_t length){
    uint64_t hash=0xcbf29ce484222325ull;
    for(size_t i=0;i<length;++i)hash=(hash^src[i])*0x100000001b3ull;
    return hash;
}
inline auto bytes(float v){
    uint32_t bits=std::bit_cast<uint32_t>(v);
    return std::array<uint8_t,4>{uint8_t(bits>>24),uint8_t(bits>>16),uint8_t(bits>>8),uint8_t(bits)};
}

struct Archive {
    struct Field {
        uint32_t offset;
        std::array<uint8_t,4> oldValue,newValue;
        unsigned id;
    };
    std::array<Field,3> fields{};
    unsigned count=0;
    void add(uint32_t offset,float oldValue,float newValue,unsigned id){
        if(oldValue!=newValue&&count<fields.size())fields[count++]={offset,bytes(oldValue),bytes(newValue),id};
    }
    void apply(uint64_t position,void* out,size_t n)const{
        if(!out||!n||position>UINT32_MAX)return;
        auto* p=static_cast<uint8_t*>(out);
        for(unsigned j=0;j<count;++j){
            const auto& f=fields[j];
            if(position>=f.offset+4u)continue;
            const size_t dst=position<f.offset?size_t(f.offset-position):0;
            if(dst>=n)continue;
            const size_t src=position>f.offset?size_t(position-f.offset):0;
            const size_t width=std::min(n-dst,4u-src);
            if(std::memcmp(p+dst,f.oldValue.data()+src,width))continue;
            std::memcpy(p+dst,f.newValue.data()+src,width);
            if(diagnostics){
                static std::atomic<unsigned> touched{0};
                const unsigned bit=1u<<f.id;
                if(!(touched.fetch_or(bit,std::memory_order_relaxed)&bit))
                    LOGR("PC city: read field=%u at=%u span=%u",f.id,f.offset,unsigned(width));
            }
        }
    }
};

inline std::unique_ptr<Archive> prepare(const std::string& path,const gamma_files::View& view,FILE* fp){
    const auto at=path.find_last_of("\\/");
    const char* leaf=path.c_str()+(at==std::string::npos?0:at+1);
    const bool levels=!_stricmp(leaf,"QUICKDAT.ARC");
    if(!levels && _stricmp(leaf,"OBJECTS.ARC"))return {};
    const auto& v=loaded;
    if(!valid(v))return {};
    Archive edit;
    // Windows maps these assets read-only. On a buffered file, preserve
    // the original position, including when a candidate offset misses.
    std::array<uint8_t,7804> data;
    auto match=[&](uint32_t start,uint32_t length,uint64_t hash){
        if(length>data.size())return false;
        size_t got=0;
        if(view.ready())got=view.read(start,data.data(),length);
        else if(fp){
            const auto previous=_ftelli64(fp);
            if(previous<0)return false;
            if(!_fseeki64(fp,start,SEEK_SET))got=std::fread(data.data(),1,length,fp);
            if(_fseeki64(fp,previous,SEEK_SET))return false;
        }
        return got==length && fingerprint(data.data(),length)==hash;
    };
    auto value=[&](uint32_t offset,float f){return !std::memcmp(data.data()+offset,bytes(f).data(),4);};
    if(levels){
        // Offsets in the USA, translated and Europe archives.
        for(uint32_t start:{1373088u,1372596u,1372796u}){
            if(!match(start,7804,0x91814db56ecea4d9ull))continue;
            if(!value(0x168,50)||!value(0x1b4,2000)||std::memcmp(data.data()+0x1d9f,"The City",9))break;
            witnesses.fetch_or(levelSource,std::memory_order_relaxed);
            edit.add(start+0x1b4,2000,float(v[0]),0);
            edit.add(start+0x168,50,float(v[1]),1);
            if(diagnostics)LOGR("PC city: Levels=%u camera=2000->%d zones=50->%d",start,v[0],v[1]);
            break;
        }
    }else{
        struct Record{uint32_t start,size,field;uint64_t hash;float old;};
        constexpr Record records[]={
            {9437140,648,602,0x4050f81ffff70154ull,200.f},
            {9097777,238,136,0xf3fa0da3de4e767eull,300.f},
            {9655909,238,136,0x066bad8a4aab32b1ull,500.f}
        };
        for(unsigned i=0;i<std::size(records);++i){
            const auto& r=records[i];
            if(!match(r.start,r.size,r.hash)||!value(r.field,r.old))continue;
            if(!i)witnesses.fetch_or(blockSource,std::memory_order_relaxed);
            edit.add(r.start+r.field,r.old,r.old*(float(v[i?3:2])/100.f),2+i);
        }
        // These are the CityDay and CityNight atmosphere owners. Their
        // settings stay untouched. The renderer consumes a temporary
        // distance vector, so the haze slider remains live.
        if(match(21411907,4973,0xc640d45951f76361ull)&&value(0xdb4,2000)&&value(0x123b,2000))
            witnesses.fetch_or(skySource,std::memory_order_relaxed);
        if(diagnostics)LOGR("PC city: objects block=%d%% roofs=%d%% fog=%d%% sources=%u",
                            v[2],v[3],fog.load(),witnesses.load());
    }
    if(!edit.count)return {};
    return std::make_unique<Archive>(edit);
}
}
