#pragma once
#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <mutex>

namespace gamma_moves {
using Clock=std::chrono::steady_clock;
using Ms=std::int64_t;
inline Ms now(){return std::chrono::duration_cast<std::chrono::milliseconds>(Clock::now().time_since_epoch()).count();}
enum class Action {none,jump,combo};
struct Settings {
    unsigned jump=0x77,combo=0x78;
    int charge=720,press=110,gap=155;
    Action key(unsigned vk) const {
        if(!vk||vk==0x76||vk==0x1b||vk==0x09)return Action::none;
        return vk==jump?Action::jump:vk==combo?Action::combo:Action::none;
    }
};
struct Sequence {
    Action action=Action::none;
    Ms since=0,last=0;
    int phase=0;
    void stop(){action=Action::none;phase=0;}
    void start(Action next,Ms t,bool repeat,bool allowed) {
        if(!allowed){stop();return;}
        if(repeat||next==Action::none)return;
        if(action==next){stop();return;} // tap again to cancel
        action=next;phase=-1;since=last=t;
    }
    // Return only our added button. Never synthesize stick input or clear a player's own buttons.
    std::uint16_t sample(const Settings& config,Ms t,bool allowed,std::uint16_t manual){
        if(action==Action::none)return 0;
        if(!allowed||t<last||t-last>350||(manual&0xf030)){stop();return 0;}
        last=t;
        if(phase<0){since=t;phase=0;}
        if(action==Action::jump){
            if(t-since<config.charge)return 0x1000;
            stop();return 0;
        }
        // Every press and release gets an observable report, even when the frame rate drops.
        if(t-since>=((phase&1)?config.gap:config.press)){
            since=t;
            if(++phase==5){stop();return 0;}
        }
        return (phase&1)?0:0x4000;
    }
};
inline Settings settings;
inline Sequence sequence;
inline std::mutex guard;
inline std::atomic<bool> running{false};
inline bool qa(){
    static const bool enabled=std::getenv("GAMMA_QA_MUTE")&&std::getenv("GAMMA_QA_FURY")&&std::getenv("GAMMA_QA_MOVES");
    return enabled;
}
inline void cancel(){
    std::lock_guard lock(guard);
    sequence.stop();running=false;
}
inline void key(Action action,bool repeat,bool allowed){
    std::lock_guard lock(guard);
    sequence.start(action,now(),repeat,allowed);
    running=sequence.action!=Action::none;
    if(qa()&&!repeat)std::fprintf(stderr,"MOVES key=%s active=%u\n",action==Action::jump?"jump":"combo",unsigned(running.load()));
}
inline std::uint16_t buttons(bool allowed,std::uint16_t manual){
    std::lock_guard lock(guard);
    const int phase=sequence.phase;
    const auto t=now();
    const auto result=sequence.sample(settings,t,allowed,manual);
    running=sequence.action!=Action::none;
    if(qa()&&(phase!=sequence.phase||!running.load()))
        std::fprintf(stderr,"MOVES phase=%d mask=%04x active=%u ms=%lld\n",sequence.phase,unsigned(result),unsigned(running.load()),static_cast<long long>(t));
    return result;
}
template<class Post>
inline void afterReturn(bool returned,Post post){
    if(!qa()||!returned)return;
    static thread_local const Ms start=now();
    static thread_local int sent=0;
    const auto elapsed=now()-start;
    if(!sent&&elapsed>=1000){post(settings.jump);sent=1;}
    else if(sent==1&&elapsed>=4200){post(settings.combo);sent=2;}
}
} // namespace gamma_moves
