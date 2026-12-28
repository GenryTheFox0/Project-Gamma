#pragma once
#include <windows.h>
#include <atomic>
#include <cstdint>
#include <array>
#include <mutex>
#include <shared_mutex>

namespace pc_sync {
// The visible lock fields stay at the title's offsets. The sleep/wakeup
// primitive needs no simulated event, dispatcher handle or wait-list allocation.
struct Critical {
    uint8_t header[4];
    uint32_t signal, links[2], count, depth, owner;
    static uint32_t load(uint32_t& word) {
        return __builtin_bswap32(std::atomic_ref<uint32_t>(word).load(std::memory_order_acquire));
    }
    static void store(uint32_t& word,uint32_t v){
        std::atomic_ref<uint32_t>(word).store(__builtin_bswap32(v),std::memory_order_release);
    }
    uint32_t add(int amount){
        std::atomic_ref<uint32_t> counter(count);
        uint32_t old=counter.load(std::memory_order_relaxed);
        for(;;){
            uint32_t n=__builtin_bswap32(old)+uint32_t(amount);
            if(counter.compare_exchange_weak(old,__builtin_bswap32(n),std::memory_order_acq_rel))return n;
        }
    }
    void initialize(uint32_t address){
        header[0]=1;header[1]=0;header[2]=4;header[3]=0;
        signal=0;links[0]=links[1]=__builtin_bswap32(address+8);
        count=UINT32_MAX;owner=depth=0;
    }
    void take(uint32_t me){store(owner,me);depth=__builtin_bswap32(1u);}
    void enter(uint32_t me){
        if(!add(1)){take(me);return;}
        if(load(owner)==me){depth=__builtin_bswap32(__builtin_bswap32(depth)+1u);return;}
        auto token=std::atomic_ref<uint32_t>(signal);
        uint32_t zero=0;
        while(!token.exchange(0,std::memory_order_acquire)){
            // Lost wakeups are impossible: the producer publishes a sticky
            // token before waking, and the wait compares the same word.
            if(!WaitOnAddress(&signal,&zero,sizeof(zero),INFINITE))SwitchToThread();
        }
        take(me);
    }
    bool tryEnter(uint32_t me){
        uint32_t free=UINT32_MAX;
        if(std::atomic_ref<uint32_t>(count).compare_exchange_strong(free,0,std::memory_order_acq_rel)){
            take(me);return true;
        }
        if(load(owner)!=me)return false;
        add(1);
        depth=__builtin_bswap32(__builtin_bswap32(depth)+1u);
        return true;
    }
    void leave(){
        uint32_t remains=__builtin_bswap32(depth)-1u;
        depth=__builtin_bswap32(remains);
        if(remains){add(-1);return;}
        store(owner,0);
        if(int32_t(add(-1))>=0){
            store(signal,1);
            WakeByAddressSingle(&signal);
        }
    }
};
static_assert(sizeof(Critical)==28 && offsetof(Critical,count)==16 && offsetof(Critical,owner)==24);
class LocalSlots {
    // Public slot numbers are a compact game index, independent of which
    // Win32 TLS slots the process and its libraries already occupy.
    mutable std::shared_mutex mutex;
    std::array<DWORD,64> keys;
public:
    LocalSlots(){keys.fill(TLS_OUT_OF_INDEXES);}
    ~LocalSlots(){for(auto n:keys)if(n!=TLS_OUT_OF_INDEXES)TlsFree(n);}
    uint32_t acquire(){
        const std::unique_lock lock(mutex);
        for(unsigned i=0;i<keys.size();++i)if(keys[i]==TLS_OUT_OF_INDEXES){
            keys[i]=TlsAlloc();
            return keys[i]==TLS_OUT_OF_INDEXES?UINT32_MAX:i;
        }
        return UINT32_MAX;
    }
    bool release(uint32_t i){
        const std::unique_lock lock(mutex);
        if(i>=keys.size()||keys[i]==TLS_OUT_OF_INDEXES||!TlsFree(keys[i]))return false;
        keys[i]=TLS_OUT_OF_INDEXES;return true;
    }
    uint32_t read(uint32_t i) const {
        const std::shared_lock lock(mutex);
        if(i>=keys.size()||keys[i]==TLS_OUT_OF_INDEXES)return 0;
        auto before=GetLastError();
        uint32_t value=uint32_t(uintptr_t(TlsGetValue(keys[i])));
        SetLastError(before);
        return value;
    }
    bool write(uint32_t i,uint32_t value)const{
        const std::shared_lock lock(mutex);
        return i<keys.size()&&keys[i]!=TLS_OUT_OF_INDEXES&&TlsSetValue(keys[i],reinterpret_cast<void*>(uintptr_t(value)));
    }
};
}
