// From the source root in a Windows developer shell
// clang++ -std=c++20 -I native examples/check_moves.cpp -o check_moves.exe
#include "b5/moves.hpp"
#include <cassert>
#include <cstdio>
using namespace gamma_moves;

int main(){
    Settings cfg;
    Sequence s;
    constexpr auto jump=Action::jump,attack=Action::combo;
    assert(cfg.key(119)==jump && cfg.key(120)==attack);
    assert(cfg.key(118)==Action::none && cfg.key(0)==Action::none);
    // F8 defaults. Repeated keydown events do not prolong the charge or restart it after release.
    s.start(jump,0,false,true);
    for(Ms t=0;t<1200;t+=10){
        s.start(jump,t,true,true);
        assert(s.sample(cfg,t,true,0)==(t<720?0x1000:0));
    }
    assert(s.action==Action::none);
    // F9. Check each down-up pair at 1 ms resolution.
    s.start(attack,1300,false,true);
    int edges=0;std::uint16_t prior=0;
    for(Ms t=0;t<=1000;++t){
        bool expected=t<110||(t>=265&&t<375)||(t>=530&&t<640);
        auto mask=s.sample(cfg,t+1300,true,0);
        assert(mask==(expected?0x4000:0));
        if(mask!=prior)++edges;
        prior=mask;
    }
    assert(edges==6 && s.action==Action::none);
    // Low-frequency report clock still exposes three separate presses.
    s.start(attack,2400,false,true);
    for(int i=0;i<6;i++)assert(s.sample(cfg,2400+200*i,true,0)==((i&1)?0:0x4000));
    // Loss of focus or UI entry abort immediately, no replay on refocus.
    for(auto a:{jump,attack}){
        s.start(a,5000,false,true);
        assert(s.sample(cfg,5000,true,0));
        assert(!s.sample(cfg,5010,false,0));
        assert(!s.sample(cfg,5011,true,0));
        s.start(a,5020,false,true);s.start(a,5021,false,true);
        assert(!s.sample(cfg,5022,true,0));
        s.start(a,5050,false,false);
        assert(!s.sample(cfg,5051,true,0));
        for(auto mask:{0x10,0x20,0x1000,0x2000,0x4000,0x8000}){
            s.start(a,6000,false,true);
            assert(s.sample(cfg,6001,true,0));
            assert(!s.sample(cfg,6002,true,mask));
            assert(!s.sample(cfg,6003,true,0));
        }
        s.start(a,8000,false,true);
        assert(s.sample(cfg,8000,true,0));
        assert(!s.sample(cfg,8351,true,0));
    }
    // Configurable key assignments, disabled jump, charge duration, and manual input precedence.
    cfg={0,121,250,80,90};
    assert(cfg.key(121)==attack && cfg.key(119)==Action::none && cfg.key(0)==Action::none);
    s.start(jump,9000,false,true);assert(s.sample(cfg,9000,true,0x0100)==0x1000);
    assert(s.sample(cfg,9249,true,0)==0x1000);assert(!s.sample(cfg,9250,true,0));
    s.start(attack,9300,false,true);assert(s.sample(cfg,9300,true,0)==0x4000);
    assert(s.sample(cfg,9380,true,0)==0);assert(s.sample(cfg,9470,true,0)==0x4000);
    std::puts("PASS F8 720ms; F9 3 X pulses; repeats, pause, cancel, focus, manual priority, stall, remapping.");
}

