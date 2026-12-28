#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include "committed_pages.hpp"
#include "frame_writer.hpp"
#include <cassert>
#include <cstdio>
#include <future>
#include <chrono>
#include <iterator>
#include <memory>
#include <vector>
#include <stdexcept>
using namespace pc_graphics;
namespace {
std::promise<void> entered,proceed;
std::vector<uint8_t> sequence;
std::vector<bool> written;
bool writeSample(const uint8_t* p,unsigned w,unsigned h) {
    if(w!=4||h!=4)throw std::runtime_error("frame size");
    if(sequence.empty()){entered.set_value();proceed.get_future().wait();}
    sequence.push_back(p[0]);
    if(p[0]==3)throw std::runtime_error("test encode failure");
    return p[0]!=2;
}
void report(bool ok){written.push_back(ok);}
}
int main() {
    constexpr size_t n=2048,bytes=n*4096;
    auto section=CreateFileMappingW(INVALID_HANDLE_VALUE,nullptr,PAGE_READWRITE|SEC_RESERVE,0,bytes,nullptr);
    assert(section);
    auto a=static_cast<uint8_t*>(MapViewOfFile(section,FILE_MAP_WRITE,0,0,bytes));
    auto b=static_cast<uint8_t*>(MapViewOfFile(section,FILE_MAP_WRITE,0,0,bytes));
    assert(a&&b&&a!=b);
    SharedCommitment<bytes> pages;
    assert(!pages.known(0)&&!pages.known(bytes)&&!pages.publish(bytes,1)&&!pages.publish(0,0));
    assert(!pages.publish(1,bytes)&&!pages.publish(1,SIZE_MAX));
    for(unsigned start:{2u,62u,126u,800u,2000u}){
        unsigned amount=start==2000?48:9;
        auto p=a+4096*start;
        assert(VirtualAlloc(p,amount*4096,MEM_COMMIT,PAGE_READWRITE)==p);
        assert(pages.publish(4096*start+1,amount*4096-2));
        p[7]=19;assert(b[4096*start+7]==19);
    }
    for(unsigned i=0;i<n;++i){
        MEMORY_BASIC_INFORMATION q{};
        assert(VirtualQuery(b+i*4096,&q,sizeof(q)));
        assert(pages.known(i*4096+4095)==(q.State==MEM_COMMIT));
    }
    std::vector<std::thread> writers;
    for(unsigned thread=0;thread<4;++thread)writers.emplace_back([&,thread]{
        for(unsigned i=thread;i<n;i+=4){
            auto p=a+i*4096;
            assert(VirtualAlloc(p,4096,MEM_COMMIT,PAGE_READWRITE)==p);
            assert(pages.publish(i*4096,1));
        }
    });
    for(auto& t:writers)t.join();
    for(unsigned i=0;i<n;++i)assert(pages.known(i*4096));
    DWORD old=0;assert(VirtualProtect(a+4096,4096,PAGE_READONLY,&old)&&pages.known(4096));
    assert(UnmapViewOfFile(a)&&UnmapViewOfFile(b)&&CloseHandle(section));
    RangeLookup<8> spans;
    bool answer=false;
    spans.add(0x7011,0x7000,4096,8,true);
    assert(spans.find(0x7fff,8,answer)&&answer);
    assert(!spans.find(0x7fff,9,answer)&&!spans.find(0x8000,8,answer));
    spans.add(0x7012,0x7000,4096,9,false);
    assert(spans.find(0x7012,9,answer)&&!answer);
    spans.add(UINTPTR_MAX-2,UINTPTR_MAX-128,4096,1,true);
    assert(!spans.find(UINTPTR_MAX-2,1,answer));
    std::printf("PASS 2048 shared Windows pages, concurrent commits, mapping versions and bounds\n");
    FrameWriter frames(writeSample,report,192,3);
    std::vector<uint8_t> wrong(63);assert(!frames.submit(std::move(wrong),4,4)&&wrong.size()==63);
    assert(frames.submit(std::vector<uint8_t>(64,1),4,4));
    assert(entered.get_future().wait_for(std::chrono::seconds(3))==std::future_status::ready);
    assert(frames.submit(std::vector<uint8_t>(64,2),4,4));
    assert(frames.submit(std::vector<uint8_t>(64,3),4,4));
    std::vector<uint8_t> busy(64,4);assert(!frames.submit(std::move(busy),4,4)&&busy.size()==64);
    proceed.set_value();frames.close();frames.close();
    assert(sequence==std::vector<uint8_t>({1,2,3}));
    assert(written==std::vector<bool>({true,false,false}));
    assert(!frames.submit(std::move(busy),4,4));
    std::printf("PASS capture memory limit, ordering, encoder failure, backlog and shutdown\n");
}