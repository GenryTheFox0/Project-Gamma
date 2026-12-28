// The audio thread owns its own voice list and CPU-local state. The mix
// and device threads exchange Windows events without emulated dispatcher
// objects, dynamic wait arrays or a per-block allocation.
namespace gamma_pc {
namespace {
struct WindowsMix {
    HANDLE work=CreateEventW(nullptr,FALSE,FALSE,nullptr);
    HANDLE done=CreateEventW(nullptr,FALSE,FALSE,nullptr);
    HANDLE cancelled=CreateEventW(nullptr,TRUE,FALSE,nullptr);
    HANDLE stop=CreateEventW(nullptr,TRUE,FALSE,nullptr);
    uint32_t mixer=0;
    ~WindowsMix(){
        for(auto event:{work,done,cancelled,stop})if(event)CloseHandle(event);
    }
    bool ready()const{return work&&done&&cancelled&&stop;}
    bool submit(){
        if(!::SetEvent(work))return false;
        HANDLE events[]={done,cancelled,stop};
        return WaitForMultipleObjects(3,events,FALSE,INFINITE)==WAIT_OBJECT_0;
    }
};
std::atomic<std::shared_ptr<WindowsMix>> voiceJob;
}
extern "C" void GammaPrepareMix(uint32_t mixer,const uint8_t* config){
    unsigned workers=0;bool single=true;
    for(int i=0;i<6;++i)if(config[i]&3){++workers;single&=config[i]==1;}
    auto job=single&&workers==1?std::make_shared<WindowsMix>():nullptr;
    if(job&&!job->ready())job.reset();
    if(job)job->mixer=mixer;
    auto old=voiceJob.exchange(job);
    if(old)::SetEvent(old->stop);
}
extern "C" bool GammaEndMix(uint32_t mixer,bool closing){
    auto job=voiceJob.load();
    if(!job || (closing&&job->mixer!=mixer))return false;
    ::SetEvent(closing?job->stop:job->cancelled);
    return true;
}
extern "C" bool GammaMixWorker(PPCContext& ctx,uint8_t* base){
    using namespace kernel;
    auto job=voiceJob.load();
    if(!job)return false;
    uint32_t pcr=uint32_t(ctx.r[13]);
    unsigned lane=R8(pcr+268);
    if(lane>=6){
        LOGE("PC audio worker: invalid voice index %u",lane);
        ::SetEvent(job->stop);ctx.r[3]=0;return true;
    }
    const auto mixer=job->mixer;
    W32(mixer+332u+4u*lane,R32(pcr+256));
    HANDLE events[]={job->stop,job->work};
    if(std::getenv("GAMMA_QA_MUTE"))LOGR("PC audio worker: Windows events active on voice %u",lane);
    const auto sp=uint32_t(ctx.r[1])-128;
    W32(sp,uint32_t(ctx.r[1]));
    PPCContext cycle=ctx;
    cycle.r[1]=sp;
    while(WaitForMultipleObjects(2,events,FALSE,INFINITE)==WAIT_OBJECT_0+1){
        if(!R32(mixer+300))break;
        cycle.r[3]=mixer;cycle.lr=0x828bc3a8u;
        sub_828BBA18(cycle,base);
        cycle.r[3]=mixer;cycle.r[4]=1;cycle.lr=0x828bc3b4u;
        sub_828BBB88(cycle,base);
        if(!::SetEvent(job->done))break;
    }
    ::SetEvent(job->stop);ctx.r[3]=0;return true;
}
}
