#pragma once
#include <atomic>
#include <cstdlib>
namespace gamma_pad {
inline std::atomic<int> preference{0};
inline std::atomic<bool> sony{false};
inline bool test(){
    static const bool enabled=std::getenv("GAMMA_QA_MUTE")&&std::getenv("GAMMA_QA_PS");
    return enabled;
}
inline bool playstation(){
    const int value=preference.load(std::memory_order_relaxed);
    return value==1 || (!value && sony.load(std::memory_order_relaxed));
}
}

