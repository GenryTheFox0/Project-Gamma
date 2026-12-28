// The USA disk reader decodes one ZIP member to a private 64 KiB workspace
// before any part of it is copied to the resource manager (826A5068).
// The translated index changes standalone positions but these blocks are
// identical. Match the complete decoded member, then its BE object header.
// In _app_ only the first 4614 bytes of Levels are in this member. Both
// target fields belong to that part. Never touch the next block or compressed
// input, and never search unrelated memory for floating-point constants.
namespace gamma_city {
struct DatasetChunk {
    uint32_t packed,decoded;
    uint64_t hash;
    const char* owner;
};
inline constexpr DatasetChunk chunks[]={
    {24851,65536,0x6ee04314fdcacabbull,"global/530"},
    {23843,65536,0x9a0f478f2d726b2cull,"_app_/304"},
    {11093,65536,0x4541423bad41134aull,"city/2415"},
    {14124,65536,0x6ce9549708985cf6ull,"city/2416"},
    {3120,15375,0x7bbdb19051a68871ull,"city/2424"},
};
inline uint32_t chunkWord(const uint8_t* src){
    uint32_t w;std::memcpy(&w,src,4);return __builtin_bswap32(w);
}
bool applyDataset(uint8_t* data,uint32_t packed,uint32_t size,uint32_t capacity){
    if(!data||capacity!=65536||size>capacity)return false;
    const DatasetChunk* chunk=nullptr;
    for(auto& c:chunks)if(c.packed==packed&&c.decoded==size){chunk=&c;break;}
    if(!chunk||fingerprint(data,size)!=chunk->hash||!valid(loaded))return false;
    Archive changes;
    auto match=[&](uint32_t at,uint32_t id,uint32_t length){
        return at<=size-12 && chunkWord(data+at)==id && chunkWord(data+at+4)==length &&
               !chunkWord(data+at+8);
    };
    auto check=[&](uint32_t offset,float value){
        return offset<=size-4 && !std::memcmp(data+offset,bytes(value).data(),4);
    };
    unsigned source=0;
    if(packed==24851||packed==23843){
        const uint32_t header=packed==24851?53658u:60910u;
        const uint32_t pos=header+12;
        if(!match(header,0x6fd2a39f,7804)||!check(pos+0x168,50)||!check(pos+0x1b4,2000))return false;
        changes.add(pos+0x1b4,2000,float(loaded[0]),0);
        changes.add(pos+0x168,50,float(loaded[1]),1);
        source=levelSource;
    }else if(packed==11093){
        constexpr uint32_t at=59800,field=at+12+136;
        if(!match(at,0x7046b6ed,238)||!check(field,300))return false;
        changes.add(field,300,300.f*(float(loaded[3])/100.f),3);
    }else if(packed==14124){
        constexpr uint32_t block=43524,roof=58209,main=block+12+602,top=roof+12+136;
        if(!match(block,0x79b2c4be,648)||!match(roof,0x7d58c6aa,238)||
           !check(main,200)||!check(top,500))return false;
        changes.add(main,200,200.f*(float(loaded[2])/100.f),2);
        changes.add(top,500,500.f*(float(loaded[3])/100.f),4);
        source=blockSource;
    }else if(packed==3120){
        constexpr uint32_t sky=9962;
        if(!match(sky,0xff0a24d7,4973)||!check(sky+12+0xdb4,2000)||
           !check(sky+12+0x123b,2000))return false;
        // The live fog control operates on the derived render vector. Keep
        // the two source atmospheres identical to the data on disk.
        source=skySource;
    }else return false;
    changes.apply(0,data,size);
    if(source)witnesses.fetch_or(source,std::memory_order_relaxed);
    if(diagnostics){
        LOGR("PC city: DATASETS %s verified, edits=%u",chunk->owner,changes.count);
        for(unsigned i=0;i<changes.count;++i){
            const auto& f=changes.fields[i];
            LOGR("PC city: DATASETS %s field=%u value=%.2f",chunk->owner,f.id,
                 double(std::bit_cast<float>(chunkWord(data+f.offset))));
        }
    }
    return true;
}
void onDecoded(uint8_t* base,uint32_t addr,uint32_t packed,uint32_t size,uint32_t capacity){
    if(!addr||addr>UINT32_MAX-size||capacity!=65536)return;
    // The authenticated first and last members bracket all shared Models
    // entries. Other datasets cannot qualify a model on their own.
    if(packed==7092&&size==65536&&buildings::enabled()&&
       fingerprint(base+addr,size)==0x49bfba81af74cbd1ull)buildings::begin();
    if(applyDataset(base+addr,packed,size,capacity)&&packed==3120)buildings::finish();
}
}
