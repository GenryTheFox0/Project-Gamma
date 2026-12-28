// Terminal errors arrive as explicit fields. Keep both host and game
// backtraces without attempting to unwind a Windows stack by a title address.
namespace {
bool FaultBytes(uint32_t x,uint32_t bytes,bool output=false) {
    if(!x||!bytes||uint64_t(x)+bytes>0x100000000ull)return false;
    auto b=reinterpret_cast<uintptr_t>(HostPtr(x)),e=b+bytes;
    while(b<e){
        MEMORY_BASIC_INFORMATION info{};
        if(!VirtualQuery(reinterpret_cast<void*>(b),&info,sizeof(info))||info.State!=MEM_COMMIT||
           (info.Protect&(PAGE_NOACCESS|PAGE_GUARD)))return false;
        if(output&&!(info.Protect&(PAGE_READWRITE|PAGE_EXECUTE_READWRITE|PAGE_WRITECOPY|PAGE_EXECUTE_WRITECOPY)))return false;
        const uintptr_t next=reinterpret_cast<uintptr_t>(info.BaseAddress)+info.RegionSize;
        if(next<=b)return false;
        b=next;
    }
    return true;
}
}
extern "C" [[noreturn]] void GammaTerminalFault(uint32_t cause,uint32_t pc,uint32_t sp,
        uint32_t code,uint32_t a,uint32_t b,uint32_t c,uint32_t d){
    const char* label=cause==0?"KeBugCheck":cause==1?"KeBugCheckEx":cause==2?"RtlUnwind":
        cause==3?"__C_specific_handler":cause==4?"Unhandled exception":"Invalid exception record";
    LOGE("PC fatal: %s at %08X sp=%08X code=%08X details=%08X,%08X,%08X,%08X",label,pc,sp,code,a,b,c,d);
    for(int i=0;i<32&&FaultBytes(sp,4);++i){
        auto prev=R32(sp);
        if(prev<=sp||prev<8||!FaultBytes(prev-8,4))break;
        const auto caller=R32(prev-8);
        if(dispatch::InCode(caller))LOGE("  title frame %08X returns to %08X",prev,caller);
        sp=prev;
    }
    void* frames[32]{};
    const auto count=CaptureStackBackTrace(0,32,frames,nullptr);
    auto module=reinterpret_cast<uintptr_t>(GetModuleHandleW(nullptr));
    for(unsigned i=0;i<count;++i){
        const auto ip=reinterpret_cast<uintptr_t>(frames[i]);
        if(ip>=module&&ip-module<0x10000000ull)LOGE("  GAMMA.exe+0x%llX",(unsigned long long)(ip-module));
    }
    logx::Flush();
    if(IsDebuggerPresent())__debugbreak();
    std::abort();
}
namespace {
struct PcScope {
    uint32_t begin,end;
    PPCFunc* callback;
};
struct PcExceptionOwner {
    uint32_t start,end;
    std::vector<PcScope> scopes;
};
struct PcExceptionTable {
    std::vector<PcExceptionOwner> entries;
    bool valid=false;
    PcExceptionTable(){
        const auto& img=gamma_data::active;
        if(img.pdata_size%8 || !FaultBytes(img.pdata,img.pdata_size))return;
        uint32_t previous=0;
        for(uint32_t j=0;j<img.pdata_size;j+=8){
            const auto header=img.pdata+j;
            const auto flags=R32(header+4);
            if(!(flags&0x80000000u))continue;
            const auto base=R32(header);
            if(base<8||!FaultBytes(base-8,8))return;
            const auto handler=R32(base-8);
            if(std::find(img.exception_handlers.begin(),img.exception_handlers.end(),handler)==img.exception_handlers.end())continue;
            const auto tab=R32(base-4),words=(flags>>8)&0x3fffffu;
            if(!FaultBytes(tab,4)||!words||base<previous||base+uint64_t(words)*4>0xffffffffu)return;
            const auto count=R32(tab);
            if(count>4096||!FaultBytes(tab,4+count*16))return;
            PcExceptionOwner owner{base,base+words*4,{}};
            previous=owner.end;
            for(uint32_t n=0;n<count;++n){
                const auto p=tab+4+16*n;
                if(!R32(p+12))continue; // finally, not a filter
                auto fn=dispatch::Find(R32(p+8));
                if(!fn)return;
                owner.scopes.push_back({R32(p),R32(p+4),fn});
            }
            if(!owner.scopes.empty())entries.emplace_back(std::move(owner));
        }
        valid=true;
    }
};
[[noreturn]] void Failure(GammaFaultWalk& w,uint32_t why) {
    if(w.pointers){mem::FreeSystem(w.pointers);w.pointers=0;}
    const bool valid=FaultBytes(w.record,20);
    const uint32_t code=valid?R32(w.record):0;
    const uint32_t flags=valid?R32(w.record+4):0;
    const uint32_t address=valid?R32(w.record+12):0;
    const uint32_t param=valid?R32(w.record+16):0;
    if(valid&&param&&FaultBytes(w.record,20+4*std::min(param,4u))){
        for(uint32_t i=0;i<std::min(param,4u);++i)LOGE("  param %u = %08X",i,R32(w.record+20+i*4));
    }
    GammaTerminalFault(valid?4:5,w.origin,w.initialStack,code,why,flags,address,param);
}
void FindNext(GammaFaultWalk& w){
    static const PcExceptionTable handlers;
    if(!handlers.valid)Failure(w,1);
    while(w.depth<64){
        auto end=std::upper_bound(handlers.entries.begin(),handlers.entries.end(),w.pc,
                [](uint32_t v,const PcExceptionOwner& o){return v<o.start;});
        if(end!=handlers.entries.begin()){
            auto& owner=*std::prev(end);
            if(w.pc<owner.end && w.pc>=4){
                while(w.scope<owner.scopes.size()){
                    const auto& entry=owner.scopes[w.scope++];
                    if(w.pc-4<entry.begin||w.pc-4>=entry.end)continue;
                    if(!w.pointers){
                        w.pointers=mem::AllocSystem(8);
                        if(!w.pointers)Failure(w,2);
                        W32(w.pointers,w.record);W32(w.pointers+4,0);
                    }
                    w.filter=entry.callback;
                    return;
                }
            }
        }
        if(!FaultBytes(w.sp,4))break;
        const auto prev=R32(w.sp);
        if(prev<=w.sp || prev<8 || !FaultBytes(prev-8,4))break;
        w.pc=R32(prev-8);
        w.sp=prev;
        ++w.depth;w.scope=0;
    }
    Failure(w,3);
}
}
extern "C" void GammaFirstFilter(GammaFaultWalk* walk) {
    auto& w=*walk;
    w.pc=w.origin;w.sp=w.initialStack;
    if(!FaultBytes(w.record,20)||w.sp<0x50u||!FaultBytes(w.sp-0x50u,0x50u,true))Failure(w,4);
    if(R32(w.record+4)&1u)Failure(w,5);
    FindNext(w);
}
extern "C" void GammaAdvanceFilter(GammaFaultWalk* walk,int32_t action){
    auto& w=*walk;
    if(action==-1){
        mem::FreeSystem(w.pointers);w.pointers=0;w.filter=nullptr;return;
    }
    // A native call stack cannot jump to a guest __except label. Preserve
    // the original fail-stop behaviour for unsupported nonlocal transfers.
    if(action!=0)Failure(w,6);
    FindNext(w);
}
