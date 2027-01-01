// Room for replacement movies with more pixels than the original ones.
// The movie player reserves one block of the title's heap: 12 MB, or 19 MB for the logos and the trailer. A larger
// picture needs more. When an enabled mod replaces the movie, ask for a block that fits. If the heap has no room, the
// original movie plays.
#include <algorithm>
#include <cstdint>
#include <fstream>
#include <string>
#include <vector>
#include "cpu/ppc_ops.h"
#include "core/log.h"
#include "game_overlay.h"

extern "C" void sub_826B4368(PPCContext&,uint8_t*);
extern "C" void sub_826B4440(PPCContext&,uint8_t*);

namespace gamma_movies {
namespace {
uint32_t call(void (*function)(PPCContext&,uint8_t*),const PPCContext& caller,uint8_t* base,uint32_t a,uint32_t b){
    PPCContext child=caller;
    child.r[1]=uint32_t(caller.r[1])-1024;
    child.r[3]=a;child.r[4]=b;child.r[5]=0;
    function(child,base);
    return uint32_t(child.r[3]);
}
// The picture size is in the first MPEG sequence header, after the tables of the movie.
uint32_t pixels(const std::filesystem::path& path){
    std::ifstream stream(path,std::ios::binary);
    std::string head(16384,'\0');
    stream.read(head.data(),std::streamsize(head.size()));
    head.resize(size_t(stream.gcount()));
    const size_t at=head.find(std::string("\0\0\1\xB3",4));
    if(at==std::string::npos||at+7>head.size())return 0;
    const auto* p=reinterpret_cast<const uint8_t*>(head.data()+at+4);
    return (uint32_t(p[0])<<4|p[1]>>4)*((p[1]&15u)<<8|p[2]);
}
std::vector<std::string> parts(const char* name){
    std::vector<std::string> result(1);
    for(unsigned n=0;*name&&n<260;++name,++n){
        if(*name==':')result.assign(1,{});
        else if(*name=='\\'||*name=='/'){if(!result.back().empty())result.emplace_back();}
        else result.back()+=*name;
    }
    return result;
}
}

void reserve(PPCContext& ctx,uint8_t* base){
    const char* name=reinterpret_cast<const char*>(base+uint32_t(ctx.r[4]));
    gamma_pc::originalMovie=false;
    const auto replacement=gamma_pc::asset(parts(name));
    if(!replacement)return;
    // Measured use: 13.8 MB at 1280x720 and 26.5 MB at 1920x1080. The original size covers 640x360.
    constexpr uint32_t kOriginal=640*360,kBytesPerPixel=12,kSpare=8u<<20;
    const uint32_t size=std::max(uint32_t(ctx.r[5]),
        ((12u<<20)+(std::max(pixels(*replacement),kOriginal)-kOriginal)*kBytesPerPixel+0xFFFFF)&~0xFFFFFu);
    // The title allocates from the same heap while the movie plays, so some room must remain.
    const uint32_t test=call(sub_826B4368,ctx,base,size+kSpare,16);
    if(test){
        call(sub_826B4440,ctx,base,test,0);
        ctx.r[5]=size;
    }else gamma_pc::originalMovie=true;
    LOGR("PC movie: %s replacement %s, block %u MB",name,test?"plays":"has no room",size>>20);
}
}
