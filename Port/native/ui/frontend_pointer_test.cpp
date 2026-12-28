// One-file test of the actual title input policy. The three original row
// moves are emulated here, with delayed focus changes tested separately.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include "frontend_pointer.hpp"
#include <cassert>
#include <cstdio>

namespace front=gamma_front_pointer;
struct MenuTest {
    front::Navigation nav;
    uint16_t previous=0,captured=0;
    int focused=0,action=-1,count=0,original=-1;
    int16_t x=0,y=0;
    uint64_t now=100;
    uint16_t sample(uint16_t buttons=0,int16_t lx=0,int16_t ly=0,bool accepted=true){
        const uint16_t down=buttons&~previous;
        previous=buttons;captured&=buttons;x=lx;y=ly;
        auto change=[&](int from,int to){
            assert(from==focused && to>=0 && to<5);
            if(accepted)focused=to;
            return accepted;
        };
        auto activate=[&](int row){
            assert(row>=3 && row==focused);
            action=row;++count;
        };
        nav.process(focused,buttons,down,captured,x,y,now,change,activate);
        now+=17;
        return buttons&~captured;
    }
    void press(uint16_t button){
        uint16_t out=sample(button);
        if(out&3){
            assert(focused<3);
            focused=(focused+(out&1?2:1))%3;
        }else if(out&0x1000){
            assert(focused<3);
            original=focused;
        }
        assert(!sample());
    }
    void mouse(front::Kind kind,int item){
        front::push(front::generation.load(),kind,item);
    }
};

int main(){
    constexpr int xs[]={190,192,185,616,634},ys[]={538,576,614,556,595};
    for(int row=0;row<5;++row){
        const int x=xs[row],y=ys[row];
        assert(front::pick(x,y,1280,720)==row);
        assert(front::pick(x*3/2,y*3/2,1920,1080)==row);
        assert(front::pick(x+320,y,1920,720)==row);
        assert(front::pick(x,y+120,1280,960)==row);
        assert(front::pick(x/2,y/2,640,360)==row);
        assert(front::pick(x*800/1280,y*600/720,800,600,false)==row);
        assert(front::pick(x*1024/1280,y*768/720,1024,768,false)==row);
        assert(front::pick(x*800/1280+160,y*600/720,1120,600,false)==row);
    }
    assert(front::pick(177,658,1280,720)==-1 && front::pick(530,586,1280,720)==-1);
    assert(front::pick(320,580,0,0)==-1);
    front::enable(true);
    MenuTest full;
    for(int step=1;step<=10;++step){
        full.press(2);assert(full.focused==step%5);
    }
    for(int step=1;step<=10;++step){
        full.press(1);assert(full.focused==(10-step)%5);
    }
    for(int row=0;row<3;++row){
        MenuTest m;
        m.focused=row;
        const int dest=row==2?4:3;
        m.press(8);assert(m.focused==dest);
        m.press(4);assert(m.focused==row);
        m.press(8);m.press(0x2000);assert(m.focused==row);
        m.press(0x1000);assert(m.original==row && !m.count);
        assert(!m.sample(0,20000,2100) && m.x==0 && m.y==0 && m.focused==dest);
        assert(!m.sample(0,13000,0) && m.x==0 && m.focused==dest);
        assert(!m.sample(0,-23000,0) && m.x==0 && m.focused==row);
        m.sample();
        assert(!m.sample(8,0,0,false) || m.focused==row);
        assert(m.nav.extra==-1 && m.focused==row);
    }
    MenuTest held;
    held.focused=2;
    held.sample(0,0,-20001);assert(held.focused==3 && !held.y);
    held.sample(0,0,-22000);assert(held.focused==3 && !held.y);
    held.sample();
    held.sample(0,0,-21000);assert(held.focused==4 && !held.y);
    held.sample();
    assert(!held.sample(0x1000) && held.action==4);
    for(int k=0;k!=16;++k)assert(!held.sample(0x1000) && held.count==1);
    held.sample();
    held.press(4);assert(held.focused==2);

    MenuTest mouse;
    mouse.mouse(front::Kind::Hover,3);
    assert(!mouse.sample() && mouse.focused==3 && !mouse.count);
    mouse.mouse(front::Kind::Click,4);
    assert(!mouse.sample() && mouse.focused==4 && !mouse.count);
    assert(!mouse.sample() && mouse.count==1 && mouse.action==4);
    mouse.sample();
    mouse.mouse(front::Kind::Back,-1);assert(!mouse.sample() && mouse.focused==0);
    mouse.mouse(front::Kind::Click,2);
    assert(mouse.sample()==2);
    for(int n=0;n<4;++n)assert(!mouse.sample()); // slow EoR focus
    mouse.focused=1;mouse.now+=150;
    assert(mouse.sample()==2);
    mouse.focused=2;
    assert(mouse.sample()==0x1000);
    assert(!mouse.sample());
    mouse.mouse(front::Kind::Wheel,2);
    mouse.mouse(front::Kind::Wheel,2);
    assert(!mouse.sample() && mouse.focused==3);
    assert(!mouse.sample() && mouse.focused==4);
    mouse.mouse(front::Kind::Click,0);
    assert(!mouse.sample() && mouse.focused==2);
    mouse.now+=1300;
    assert(!mouse.sample() && mouse.nav.target<0);
    mouse.mouse(front::Kind::Click,3);
    front::enable(false);
    front::enable(true);
    assert(!mouse.sample() && mouse.focused==2 && mouse.count==1);
    front::enable(false);
    std::puts("PASS 25 scaled hits, 20 vertical moves, horizontal return, stick, held keys, delayed clicks, wheel, re-entry");
}
