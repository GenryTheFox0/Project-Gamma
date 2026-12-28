// Local PC data pack. Import once via the normal, pinned USA loader. Do not
// redistribute the generated data. The game never executes or stores a PPC code section.
#include "paths.h"
#include "branch.h"
#include <bcrypt.h>
#include <array>
#include <cstring>
#include <limits>
#include <string>
#include <utility>
namespace gamma_data {
namespace fs=std::filesystem;
using Bytes=std::vector<uint8_t>;
constexpr uint32_t version=1;
constexpr uint32_t maxData=64u<<20;
constexpr uint32_t tag=0x534507F1;
constexpr uint32_t executionInfo=0x40006;
constexpr char expected[]="GAMMA_PACKAGE_DIGEST";
static bool mounted=false;
bool VerifiedDesktopData(){return mounted;}
struct Block{uint32_t va,offset,size;};
static std::vector<Block> layout;
static Bytes staging;
uint32_t mappedLength=0;
bool transfer(uint8_t* mem) {
    if(!mounted||staging.empty()||layout.empty())return false;
    size_t written=0;
    for(const auto& part:layout){
        std::memcpy(mem+part.va,staging.data()+part.offset,part.size);
        written+=part.size;
    }
    LOGR("PC load: %zu initialized bytes in %zu ranges, no duplicate image",written,layout.size());
    Bytes().swap(staging);
    std::vector<Block>().swap(layout);
    return true;
}
constexpr auto slots=(gamma16::kEnd-gamma16::kFirst)/16;
static std::array<uint32_t,slots> targets{};
uint32_t NativeTarget(uint32_t slot){
    if(!mounted||slot<gamma16::kFirst||slot>=gamma16::kEnd||(slot&15u))return 0;
    return targets[(slot-gamma16::kFirst)/16];
}
fs::path location(){ return gamma_paths::assets()/L"Gamma-PC.gdat"; }
std::string hash(const Bytes& data){
    BYTE sum[32]{};
    BCRYPT_ALG_HANDLE alg=nullptr;
    if(data.empty() || data.size()>maxData ||
       BCryptOpenAlgorithmProvider(&alg,BCRYPT_SHA256_ALGORITHM,nullptr,0)<0)return {};
    const auto rc=BCryptHash(alg,nullptr,0,const_cast<PUCHAR>(data.data()),ULONG(data.size()),sum,sizeof(sum));
    BCryptCloseAlgorithmProvider(alg,0);
    if(rc<0)return {};
    std::string hex;
    for(uint8_t v:sum){hex+="0123456789abcdef"[v>>4];hex+="0123456789abcdef"[v&15];}
    return hex;
}
struct Writer {
    Bytes b;
    void put(uint32_t v){for(int i=0;i<4;i++)b.push_back(uint8_t(v>>(i*8)));}
    void name(const std::string& n){put(uint32_t(n.size()));b.insert(b.end(),n.begin(),n.end());}
};
uint32_t be(const Bytes& b,size_t at){
    return uint32_t(b[at])<<24|uint32_t(b[at+1])<<16|uint32_t(b[at+2])<<8|b[at+3];
}
void setbe(Bytes& b,size_t at,uint32_t v){for(int i=0;i<4;++i)b[at+i]=uint8_t(v>>(24-i*8));}
bool encode(const xex::Image& img,Bytes& bytes){
    if(img.base!=0x82000000u || img.title_id!=tag || img.memory.size()!=0x14A0000u || img.header.size()<24)return false;
    Writer w;
    for(auto n:{0x344D4147u,version,tag,img.base,img.entry,uint32_t(img.memory.size()),img.stack_size,img.heap_size,
                img.pdata,img.pdata_size,img.tls.slots,img.tls.raw_data,img.tls.data_size,img.tls.raw_size})w.put(n);
    const auto& h=img.header;
    size_t off=0;
    for(size_t a=24;a+8<=h.size() && (a-24)/8<be(h,20);a+=8)
        if(be(h,a)==executionInfo){off=be(h,a+4);break;}
    if(!off || off+24>h.size())return false;
    w.b.insert(w.b.end(),h.begin()+off,h.begin()+off+24);
    for(uint32_t va=gamma16::kFirst;va<gamma16::kEnd;va+=16) w.put(gamma16::BranchTarget(img,va));
    w.put(uint32_t(img.import_libraries.size()));
    for(auto& lib:img.import_libraries){
        w.name(lib.name); w.put(uint32_t(lib.imports.size()));
        for(auto& sym:lib.imports){w.put(sym.record);w.put(uint32_t(sym.ordinal)|(sym.function?0x10000u:0u));}
    }
    w.put(uint32_t(img.resources.size()));
    for(auto& r:img.resources){w.name(r.name);w.put(r.va);w.put(r.size);}
    // Preserve initialized read-only data, writable globals, TLS, unwind and
    // asset tables. The recompiled dispatch table supplies executable behavior.
    unsigned count=0;
    size_t nAt=w.b.size();w.put(0);
    for(auto& sec:img.sections){
        if(!sec.size || (sec.flags&(xex::kExecute|xex::kCode)))continue;
        if(!img.Contains(sec.va,sec.size))return false;
        const auto start=img.Ptr(sec.va);
        auto n=sec.size;
        while(n && !start[n-1])--n;
        if(!n)continue;
        ++count;w.put(sec.va);w.put(n);
        w.b.insert(w.b.end(),start,start+n);
    }
    // Inline jump tables are data even when the linker put them between code
    // ranges. The compiler's switch boundaries identify them precisely.
    static constexpr uint32_t tables[][2]={
#include "table_ranges.inc"
    };
    for(const auto& loc:tables){
        const auto va=loc[0],n=loc[1];
        if(!img.Contains(va,n))return false;
        ++count;w.put(va);w.put(n);
        w.b.insert(w.b.end(),img.Ptr(va),img.Ptr(va)+n);
    }
    // 6534 attaches handler and scope references before the body, even
    // though its .pdata is separate. Retain metadata only for C filters.
    if(!img.Contains(img.pdata,img.pdata_size))return false;
    for(uint32_t pos=0;pos+8<=img.pdata_size;pos+=8){
       if(!(img.U32(img.pdata+pos+4)&0x80000000u))continue;
       auto entry=img.U32(img.pdata+pos);
       if(entry<8 || !img.Contains(entry-8,8))continue;
       const auto handler=img.U32(entry-8);
       const auto table=img.U32(entry-4);
       bool isC=false;
       for(auto& lib:img.import_libraries)for(auto& it:lib.imports)
          if(it.function && it.ordinal==0x1a5 && it.record==handler)isC=true;
       if(!isC || !img.Contains(table,4))continue;
       const auto scopes=img.U32(table);
       if(scopes>4096 || !img.Contains(table,4+scopes*16))return false;
       ++count;w.put(entry-8);w.put(8);
       w.b.insert(w.b.end(),img.Ptr(entry-8),img.Ptr(entry));
       if(table>=gamma16::kFirst && table<gamma16::kCodeEnd){
         ++count;w.put(table);w.put(4+scopes*16);
         w.b.insert(w.b.end(),img.Ptr(table),img.Ptr(table)+4+scopes*16);
       }
    }
    // The title record describes the achievement catalogue but the ordinary
    // data sections omit its bytes. Import just the original resource locally.
    bool hasAwards=false;
    for(const auto& r:img.resources) if(r.name=="534507F1"){
        if(hasAwards || r.size!=547622 || !img.Contains(r.va,r.size))return false;
        const auto* data=img.Ptr(r.va);
        if(std::memcmp(data,"XDBF",4)!=0)return false;
        ++count;w.put(r.va);w.put(r.size);
        w.b.insert(w.b.end(),data,data+r.size);
        hasAwards=true;
    }
    if(!hasAwards || !count || w.b.size()>maxData)return false;
    for(int i=0;i<4;++i)w.b[nAt+i]=uint8_t(count>>(i*8));
    bytes=std::move(w.b);return true;
}
bool importTitle(const app::GameFiles& game){
    if(!game.update.empty() || game.config || game.xex.empty())return false;
    xex::Image img{};std::string error;Bytes blob;
    if(!img.Load(game.xex,error) || !encode(img,blob))return false;
    auto digest=hash(blob);
    if(digest.empty() || (sizeof(expected)>1 && digest!=expected))return false;
    std::error_code ec;
    auto dest=location();
    fs::create_directories(dest.parent_path(),ec);
    if(ec)return false;
    auto temp=dest;temp+=L"."+std::to_wstring(GetCurrentProcessId())+L".tmp";
    HANDLE file=CreateFileW(temp.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
    if(file==INVALID_HANDLE_VALUE)return false;
    DWORD written=0;
    const bool ok=WriteFile(file,blob.data(),DWORD(blob.size()),&written,nullptr)&&written==blob.size()&&FlushFileBuffers(file);
    CloseHandle(file);
    if(!ok||!MoveFileExW(temp.c_str(),dest.c_str(),MOVEFILE_REPLACE_EXISTING|MOVEFILE_WRITE_THROUGH)){
        DeleteFileW(temp.c_str());return false;
    }
    return true;
}
struct Reader {
    const Bytes& buf;size_t pos=0;bool ok=true;
    uint32_t get(){if(!ok||buf.size()-pos<4){ok=false;return 0;}uint32_t n=0;std::memcpy(&n,buf.data()+pos,4);pos+=4;return n;}
    bool copy(uint8_t* out,size_t n){if(!ok||n>buf.size()-pos)return ok=false;std::memcpy(out,buf.data()+pos,n);pos+=n;return true;}
    std::string name(){auto n=get();if(n>256||n>buf.size()-pos){ok=false;return {};}
        std::string s((const char*)buf.data()+pos,n);pos+=n;return s;}
};
bool decode(const Bytes& buf,xex::Image& out){
    if(sizeof(expected)<=1 || hash(buf)!=expected)return false;
    Reader r{buf};xex::Image img{};
    if(r.get()!=0x344D4147u||r.get()!=version||r.get()!=tag)return false;
    img.title_id=tag;img.base=r.get();img.entry=r.get();auto len=r.get();
    if(img.base!=0x82000000u||len!=0x14A0000u)return false;
    img.stack_size=r.get();img.heap_size=r.get();img.pdata=r.get();img.pdata_size=r.get();
    img.tls={r.get(),r.get(),r.get(),r.get()};
    // Only the execution ID is used by the remaining XAM compatibility call.
    img.header.resize(56);
    setbe(img.header,20,1);setbe(img.header,24,executionInfo);setbe(img.header,28,32);
    if(!r.copy(img.header.data()+32,24))return false;
    auto includes=[&](uint32_t addr,uint32_t sz){
        return addr>=img.base && uint64_t(addr)+sz<=uint64_t(img.base)+len;
    };
    std::vector<Block> ranges;
    for(auto& target:targets){
        target=r.get();
        if(target&&(target<gamma16::kText||target>=gamma16::kCodeEnd||(target&3u)))return false;
    }
    const unsigned libs=r.get();if(libs>64)return false;
    for(unsigned i=0;i<libs;++i){
        auto& lib=img.import_libraries.emplace_back();
        lib.name=r.name();const unsigned n=r.get();if(n>65536)return false;
        for(unsigned j=0;j<n;++j){
            auto a=r.get();auto f=r.get();if(!includes(a,4))return false;
            lib.imports.push_back({a,uint16_t(f),bool(f&65536u)});
        }
    }
    const unsigned assets=r.get();if(assets>4096)return false;
    for(unsigned i=0;i<assets;++i){
        auto name=r.name();auto a=r.get();auto n=r.get();if(!includes(a,n))return false;
        img.resources.push_back({std::move(name),a,n});
    }
    const unsigned blocks=r.get();if(!blocks || blocks>4096)return false;
    for(unsigned i=0;i<blocks;++i){
        auto a=r.get();auto n=r.get();
        if(!includes(a,n)||r.pos>buf.size()||n>buf.size()-r.pos)return false;
        ranges.push_back({a,uint32_t(r.pos),n});r.pos+=n;
    }
    if(!r.ok||r.pos!=buf.size())return false;
    layout=std::move(ranges);mappedLength=len;out=std::move(img);return true;
}
bool load(xex::Image& img){
    if(!fs::is_directory(gamma_paths::title()/L"data") || sizeof(expected)<=1)return false;
    std::ifstream f(location(),std::ios::binary|std::ios::ate);
    if(!f || f.tellg()<=0 || f.tellg()>maxData)return false;
    Bytes b(static_cast<size_t>(f.tellg()));
    f.seekg(0);
    if(!f.read((char*)b.data(),b.size())||!decode(b,img))return false;
    staging=std::move(b);return true;
}
} // namespace gamma_data
