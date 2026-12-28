// USA EoR's frame counters and the 16 presentation slots. Keep the 60 Hz
// simulation clock independent of window refresh, vsync and the 30 fps cap.
namespace {
constexpr uint32_t kRefreshHz=60;
std::atomic<uint64_t> pcPresentation{0};
std::once_flag pcClockStarted;
void WindowsFrameTick(PPCContext& ctx,uint32_t dev) {
    if(dev<65536 || dev>UINT32_MAX-21700 ||
       !mem::IsCommitted(dev+16544u)||!mem::IsCommitted(dev+16712u))return;
    const auto lock=dev+16712u;
    const auto level=TakeDisplayLock(lock);
    const uint32_t count=R32(dev+16548u)+1;
    W32(dev+16548u,count);
    W32(dev+16552u,uint32_t(ppc_timebase()));
    uint32_t read=R32(dev+16700u),end=R32(dev+16704u);
    for(unsigned i=0;i<16 && read!=end;++i){
        const auto slot=dev+16572u+(read&15)*8;
        if(R32(slot+4)>count)break;
        W32(dev+16568u,R32(dev+16568u)+1);
        // Visible fronts are already owned by the DXGI swap chain.
        // An empty slot releases the title's outstanding present wait.
        if(!R32(slot)){
            const auto waiter=R32(dev+10900u);
            if(waiter&&mem::IsCommitted(waiter+4))W32(waiter+4,0);
        }
        W32(dev+21696u,uint32_t(ppc_timebase()));
        W32(dev+16700u,++read);
    }
    if(const auto fn=R32(dev+16544u)){
        const uint32_t data=uint32_t(ctx.r[1])-192;
        W32(data,count);W32(data+4,R32(dev+16568u));W32(data+8,0);
        CallGuest(ctx,fn,{data});
    }
    DropDisplayLock(lock,level);
}
void StartWindowsClock(){
    StartHostThread("GAMMA frame clock",[](PPCContext& ctx){
        using namespace std::chrono;
        HANDLE timer=CreateWaitableTimerExW(nullptr,nullptr,0x2,TIMER_MODIFY_STATE|SYNCHRONIZE);
        if(!timer)timer=CreateWaitableTimerW(nullptr,FALSE,nullptr);
        constexpr auto cadence=nanoseconds(1000000000/kRefreshHz);
        auto now=steady_clock::now(),next=now;
        for(;;){
            now=steady_clock::now();
            if(now-next>cadence*3)next=now;
            next+=cadence;
            auto ns=duration_cast<nanoseconds>(next-now).count();
            if(ns>0){
                LARGE_INTEGER due{};due.QuadPart=-std::max<long long>(1,(ns+99)/100);
                if(timer&&SetWaitableTimer(timer,&due,0,nullptr,nullptr,FALSE))
                    WaitForSingleObject(timer,100);
                else std::this_thread::sleep_until(next);
            }
            const auto binding=pcPresentation.load(std::memory_order_acquire);
            if(!binding)continue;
            const auto fn=uint32_t(binding>>32),device=uint32_t(binding);
            if(fn==0x82884EF8u)WindowsFrameTick(ctx,device);
            else CallGuest(ctx,fn,{0u,device});
        }
    });
}
struct Display{uint32_t width,height;bool wide;};
Display CurrentDisplay(){return app::Widescreen()?Display{1280,720,true}:Display{640,480,false};}
}
