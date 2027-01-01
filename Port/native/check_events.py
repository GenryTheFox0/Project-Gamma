"""Test the actual wake-up functions of the Windows event overlay."""
from source_edit import source
from test_bench import RUNTIME,compiler,include,overlay,scratch
actual=source(overlay('pc_objects.cpp'))
s=actual[:actual.index("uint32_t NewHandle(")]
# The tested wakeup functions below operate on real condition variables.
# They are isolated from the title's unrelated thread registration machinery.
s+="""
uint8_t* g_base=nullptr;
Thread* Current(){return nullptr;}
bool RunApcs(Thread&){return false;}
void SuspendPoint(){}
"""
s+=actual[actual.index("void SetSignal("):actual.index("KERNEL_EXPORT(0x7F, KePulseEvent)")]
s+=actual[actual.index("int32_t SetEvent(Object& o)"):actual.index("int32_t ReleaseSemaphore(")]
s+=r"""
}
#include <cassert>
#include <cstdio>
using namespace kernel;
void until_waiting(ObjectRef o,size_t n){
    for(int i=0;i<2000;++i){
        {std::lock_guard lk(DispatchLock());if(o->waiters.size()==n)return;}
        std::this_thread::sleep_for(std::chrono::milliseconds(1));
    }
    assert(false);
}
int main(){
    auto a=std::make_shared<Object>(ObjType::Event);
    auto b=std::make_shared<Object>(ObjType::Event);
    assert(PulseExisting(*a)==0);
    assert(Wait({a},false,0,false)==kTimeout);
    constexpr int64_t limit=-30000000LL;
    for(int all=0;all<2;++all){
        a->notification=bool(all);
        std::thread t1([&]{assert(Wait({b,a},false,limit,false)==1);});
        std::thread t2([&]{assert(Wait({a},false,limit,false)==0);});
        until_waiting(a,2);
        PulseExisting(*a);
        until_waiting(a,all?0:1);
        if(!all)PulseExisting(*a);
        t1.join();t2.join();
        assert(Wait({a},false,0,false)==kTimeout);
    }
    std::thread t3([&]{assert(Wait({a,b},true,limit,false)==0);});
    until_waiting(a,1);PulseExisting(*a);
    SetEvent(*b);PulseExisting(*a);t3.join();
    assert(Wait({b},false,0,false)==kTimeout);
    a->notification=false;
    for(int i=0;i<100;++i){
        std::thread t4([&]{assert(Wait({a},false,limit,false)==0);SetEvent(*b);});
        assert(WaitFor({b},false,limit,false,a.get())==0);
        t4.join();
    }
    puts("Timed waits, pulse wake-all, single wake, wait-all, 100 atomic handoffs passed");
}
"""
with scratch('gamma-events-') as work:
    work.run([work.build('events',[compiler(),'-std=c++20','-O2','-D_CRT_SECURE_NO_WARNINGS',*include(RUNTIME)],code=s)],
             timeout=12)
