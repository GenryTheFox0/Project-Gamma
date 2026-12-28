#define NOMINMAX
#include "pc_locks.hpp"
#include <cassert>
#include <cstdio>
#include <thread>
#include <barrier>
#include <vector>
int main(){
    pc_sync::Critical section{};
    section.initialize(0x70000000);
    pc_sync::LocalSlots slots;
    auto id=slots.acquire();
    assert(id<64);
    assert(slots.write(id,0x40506070));
    section.enter(20);assert(!section.tryEnter(21));assert(section.tryEnter(20));section.leave();section.leave();
    unsigned counter=0;
    std::barrier start(8);
    std::vector<std::thread> threads;
    for(unsigned n=1;n<=8;n++)threads.emplace_back([&,n]{
        assert(slots.read(id)==0);
        assert(slots.write(id,0x41800000u+n));
        start.arrive_and_wait();
        for(unsigned j=0;j<32000;++j){
            if(j%3!=0||!section.tryEnter(n))section.enter(n);
            section.enter(n);assert(section.tryEnter(n));
            ++counter;
            assert(pc_sync::Critical::load(section.owner)==n);
            section.leave();section.leave();section.leave();
            assert(slots.read(id)==0x41800000u+n);
        }
    });
    for(auto& t:threads)t.join();
    assert(counter==256000&&section.count==UINT32_MAX&&!section.depth&&!section.owner&&!section.signal);
    assert(slots.read(id)==0x40506070);
    assert(slots.release(id)&&!slots.release(id));
    assert(slots.acquire()==id&&slots.read(id)==0);
    puts("Windows critical sections: 256000 protected increments, recursive entry, try and TLS reuse passed");
}
