namespace gamma_sim {
bool fast=false;
double interval(double standard) {
    const bool match=std::abs(standard-1.0/60.0)<0.0000001;
    const auto selected=match&&fast?double(1.f/120.f):standard;
    if(std::getenv("GAMMA_QA_MUTE"))LOGR("Beta5 physics original=%.9f selected=%.9f",standard,selected);
    return selected;
}
int budget(double step) {return fast && std::abs(step-1.0/120.0)<0.0000001?6:3;}
void sample(double dt){
    static const bool trace=std::getenv("GAMMA_QA_MUTE")&&std::getenv("GAMMA_QA_TIMES");
    if(!trace)return;
    static thread_local unsigned ticks{};
    static thread_local double simulated{};
    static thread_local ULONGLONG first=GetTickCount64();
    ++ticks;simulated+=dt;
    if(ticks==1||ticks%120==0)LOGR("Beta5 step=%u dt=%.9f sim=%.4f elapsed=%llu",ticks,dt,simulated,GetTickCount64()-first);
}
}
