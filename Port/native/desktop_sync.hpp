#pragma once
#include <windows.h>
#include <atomic>
#include <cstdint>
#include <utility>
#include <intrin.h>

// Lock words are visible to inline title code too. Use the actual word for
// the CAS and address wait. Hash collisions only cause an extra wake attempt.
namespace pc_sync {
inline std::atomic_uint pending[1024]{};
inline auto& lane(uint32_t* p) noexcept {
    const auto v=reinterpret_cast<uintptr_t>(p);
    return pending[((v>>4)^(v>>14))&1023];
}
inline bool attemptWord(uint32_t* p,uint32_t owner) noexcept {
    uint32_t none=0;
    return std::atomic_ref<uint32_t>(*p).compare_exchange_strong(none,__builtin_bswap32(owner));
}
inline void acquireWord(uint32_t* p,uint32_t owner) noexcept {
    if(attemptWord(p,owner))return;
    std::atomic_ref<uint32_t> v(*p);
    for(unsigned i=0;i<24;i++){
        _mm_pause();
        if(!v.load(std::memory_order_relaxed)&&attemptWord(p,owner))return;
    }
    auto& count=lane(p);
    count.fetch_add(1);
    for(;;){
        uint32_t observed=v.load();
        if(!observed){
            if(attemptWord(p,owner))break;
            continue;
        }
        // A few hand-written producers clear the word without signalling.
        // A bounded wait keeps those compatible without polling a CPU core.
        WaitOnAddress(p,&observed,sizeof observed,2);
    }
    count.fetch_sub(1);
}
inline void releaseWord(uint32_t* p) noexcept {
    std::atomic_ref<uint32_t>(*p).store(0);
    if(lane(p).load())WakeByAddressSingle(p);
}
// Preserve the previous-level token for old callers. This never changes the
// host thread's priority or affinity, and is shared by indirect callbacks.
inline uint8_t exchangeLevel(uint8_t next) noexcept {
    static thread_local uint8_t token=0;
    return std::exchange(token,next);
}
}
