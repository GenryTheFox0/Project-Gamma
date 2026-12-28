// Isolated QA only. The data format is milliseconds followed by the
// controller mask, down/up durations, both axis pairs, and left/right trigger.
#include <cstdio>
#include <vector>
#include <algorithm>
static bool GammaQaPath(input::Pad& p,long long ms) {
    struct Step{long long from,to;unsigned keys;int down,period,x,y,u,v,lt,rt;};
    static const std::vector<Step> path=[]{
        std::vector<Step> data;
        auto name=std::getenv("GAMMA_QA_ROUTE");
        if(!name || !*name || !std::getenv("GAMMA_QA_MUTE"))return data;
        if(auto* f=std::fopen(name,"r")){
            Step s{};
            while(data.size()<200 && std::fscanf(f,"%lld %lld %x %d %d %d %d %d %d %d %d",
                &s.from,&s.to,&s.keys,&s.down,&s.period,&s.x,&s.y,&s.u,&s.v,&s.lt,&s.rt)==11)data.push_back(s);
            std::fclose(f);
        }
        return data;
    }();
    if(path.empty() || ms<path.front().from)return false;
    p={};p.connected=true;
    for(const auto& step:path){
        if(ms>=step.from && ms<step.to){
            if(step.period<=0 || (ms-step.from)%step.period<step.down)p.buttons|=step.keys;
            if(step.x)p.lx=int16_t(step.x);
            if(step.y)p.ly=int16_t(step.y);
            if(step.u)p.rx=int16_t(step.u);
            if(step.v)p.ry=int16_t(step.v);
            if(step.lt)p.left_trigger=uint8_t(step.lt);
            if(step.rt)p.right_trigger=uint8_t(step.rt);
        }
    }
    return true;
}
