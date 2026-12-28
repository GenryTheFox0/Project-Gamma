#pragma once
#include <windows.h>
#include <d3d12.h>
#include <atomic>
#include <mutex>
#include <memory>
#include <unordered_map>
#include "xdk/hulk_6534_event.h"
namespace gpu { class Backend; }
namespace gamma_gpu {
using hulk::xex6534::EventStatus;
// Each submission has an independent lifetime. Reuse of a query by the
// title can never make a stale completion appear on a new submission.
class Marker {
    std::atomic<ID3D12Fence*> fence_{nullptr};
    std::atomic<EventStatus> status_{EventStatus::Pending};
    uint64_t value_=0,deadline_=0;
    std::atomic<uint32_t> published_{0},polls_{0};
    std::once_flag setup_;
    HANDLE complete_=nullptr;
public:
    Marker()=default;
    Marker(const Marker&)=delete;
    ~Marker(){if(complete_)CloseHandle(complete_);if(auto* f=fence_.load(std::memory_order_acquire))f->Release();}
    void Finish(bool ok) {
        auto expected=EventStatus::Pending;
        status_.compare_exchange_strong(expected,ok?EventStatus::Complete:EventStatus::Failed,std::memory_order_release);
        published_.store(2,std::memory_order_release);
        WakeByAddressAll(&published_);
    }
    void Arm(ID3D12Fence* f,uint64_t v) {
        f->AddRef();
        value_=v;
        deadline_=GetTickCount64()+5000;
        fence_.store(f,std::memory_order_release);
        published_.store(1,std::memory_order_release);
        WakeByAddressAll(&published_);
    }
    bool RepeatedPoll(){return polls_.fetch_add(1,std::memory_order_relaxed)>=3;}
    void PauseUntilReady(){
        // Repeated GetData from the same caller must not starve the
        // render owner. Never hold the submission lock while parking.
        uint32_t zero=0;
        if(!published_.load(std::memory_order_acquire)){
            WaitOnAddress(&published_,&zero,sizeof(zero),1);
            return;
        }
        auto* f=fence_.load(std::memory_order_acquire);
        if(!f||Status()!=EventStatus::Pending)return;
        std::call_once(setup_,[&]{
            HANDLE h=CreateEventW(nullptr,TRUE,FALSE,nullptr);
            if(!h)return;
            if(FAILED(f->SetEventOnCompletion(value_,h))){CloseHandle(h);return;}
            complete_=h;
        });
        if(complete_)WaitForSingleObject(complete_,1);
        else SwitchToThread();
    }
    EventStatus Status(){
        auto result=status_.load(std::memory_order_acquire);
        if(result!=EventStatus::Pending)return result;
        if(auto* f=fence_.load(std::memory_order_acquire)){
            const auto v=f->GetCompletedValue();
            if(v==UINT64_MAX)Finish(false);
            else if(v>=value_)Finish(true);
            else if(GetTickCount64()>deadline_)Finish(false);
        }
        return status_.load(std::memory_order_acquire);
    }
};
class Markers {
public:
    using Ticket=std::shared_ptr<Marker>;
private:
    std::unordered_map<uint32_t,Ticket> table;
public:
    Ticket Issue(uint32_t q){
        auto t=std::make_shared<Marker>();table.insert_or_assign(q,t);return t;
    }
    Ticket Find(uint32_t q) const{
        const auto i=table.find(q);
        return i==table.end()?Ticket{}:i->second;
    }
    void Release(uint32_t q,const Ticket& t){
        auto i=table.find(q);if(i!=table.end()&&i->second==t)table.erase(i);
    }
};
}
namespace gpu { bool PublishMarker(Backend&,gamma_gpu::Marker&); }
