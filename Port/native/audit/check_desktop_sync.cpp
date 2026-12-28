#include "desktop_sync.hpp"
#include <cassert>
#include <vector>
#include <thread>
#include <array>
#include <cstdio>
int main(){
    std::array<uint32_t,4097> words{};
    auto* a=&words[0];auto* b=&words[4096];
    using namespace pc_sync;
    // Windows readers must see the same owner bytes as inlined title code.
    assert(attemptWord(a,0x01020304));
    assert(*a==0x04030201);
    assert(!attemptWord(a,0x05060708));
    releaseWord(a);
    assert(exchangeLevel(2)==0);
    assert(exchangeLevel(7)==2);
    int seen[2]={};
    std::atomic_uint barrier{0};
    std::vector<std::thread> v;
    for(unsigned i=1;i<=8;++i)v.emplace_back([&,i]{
        assert(exchangeLevel(2)==0);
        const unsigned k=i&1;auto* p=k?a:b;
        barrier++;
        while(barrier.load()<8)_mm_pause();
        for(unsigned j=0;j<80000;j++){
            acquireWord(p,i);
            assert(std::atomic_ref<uint32_t>(*p).load()==__builtin_bswap32(i));
            ++seen[k];
            releaseWord(p);
        }
        assert(exchangeLevel(0)==2);
    });
    for(auto& t:v)t.join();
    assert(exchangeLevel(0)==7);
    assert(seen[0]==320000&&seen[1]==320000);
    assert(*a==0&&*b==0);
    acquireWord(a,99);
    std::thread wake([&]{acquireWord(a,24);releaseWord(a);});
    for(int i=0;i<2000&&!lane(a).load();++i)Sleep(1);
    assert(lane(a).load());
    // Simulate a remaining title-side store without a matching wake.
    std::atomic_ref<uint32_t>(*a).store(0);
    wake.join();assert(!*a);
    for(auto& count:pending)assert(count.load()==0);
    std::puts("PASS 640000 exclusive operations, owner words, per-thread scope, unnotified store");
}